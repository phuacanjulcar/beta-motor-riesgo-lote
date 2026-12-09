"""Construcción de variables por pallet y marcado de lecturas sospechosas."""
import pandas as pd

PULPA_MIN, PULPA_MAX = -0.5, 0.5
VALOR_MIN_FISICO, VALOR_MAX_FISICO = -3.0, 40.0  # fuera de esto la lectura es físicamente imposible para pulpa
RACHA_PEGADO = 6  # lecturas idénticas seguidas
RACHA_SIN_DATO = 3  # horas seguidas sin lectura

FEATURES = ["min_a_tunel", "pulpa_media", "horas_fuera_rango", "temp_ingreso_tunel"]


def marcar_lecturas(lec: pd.DataFrame) -> pd.DataFrame:
    """Agrega columnas booleanas: imposible, pegado, sin_dato, anomala (para gráfico y reglas)."""
    lec = lec.sort_values(["lot_id", "fecha_hora"]).reset_index(drop=True)
    lec["sin_dato"] = lec["valor"].isna()
    lec["imposible"] = lec["valor"].notna() & ((lec["valor"] < VALOR_MIN_FISICO) | (lec["valor"] > VALOR_MAX_FISICO))
    frio = lec["punto"] != "TUNEL"
    nuevo = (lec["valor"] != lec["valor"].shift()) | (lec["lot_id"] != lec["lot_id"].shift()) | lec["valor"].isna()
    racha = nuevo.cumsum()
    largo = lec.groupby(racha)["valor"].transform("size")
    lec["pegado"] = frio & lec["valor"].notna() & (largo >= RACHA_PEGADO)
    nuevo_sd = (lec["sin_dato"] != lec["sin_dato"].shift()) | (lec["lot_id"] != lec["lot_id"].shift())
    largo_sd = lec.groupby(nuevo_sd.cumsum())["sin_dato"].transform("size")
    lec["hueco"] = lec["sin_dato"] & (largo_sd >= RACHA_SIN_DATO)
    lec["anomala"] = lec["sin_dato"] | lec["imposible"] | lec["pegado"]  # (las marcas de AI-M01 de abajo no cambian esta columna)
    return _marcas_ai_m01(lec, ["lot_id", "equipo"])


# ---------------------------------------------------------------- AI-M01 completo (Fase 6)
SALTO_MAX_C = 3.0  # [DE] un sensor de cámara o contenedor no cambia más de 3 °C entre dos lecturas seguidas: es el sensor, no la fruta
SILENCIO_INTERVALOS = 3  # más de 3 intervalos sin lectura de un equipo = SILENCIO (DQ-05)


def _marcas_ai_m01(lec: pd.DataFrame, clave: list[str]) -> pd.DataFrame:
    """SALTO_IMPOSIBLE, HORA_SIN_ZONA y SILENCIO. Solo agregan columnas booleanas (y `silencio_min`): NUNCA tocan el valor medido.
    El salto solo se mira en cámara y contenedor: en el túnel un cambio brusco es normal (entra carga a temperatura de campo)."""
    lec = lec.sort_values(clave + ["fecha_hora"]).reset_index(drop=True)
    g = lec.groupby(clave, sort=False)
    v1, v2 = g["valor"].shift(1), g["valor"].shift(2)
    zona = lec["zona"] if "zona" in lec else lec["punto"]
    frio = ~zona.astype(str).str.upper().str.contains("TUN")
    salto = frio & ((lec["valor"] - v1).abs() > SALTO_MAX_C)
    vuelta = salto & salto.groupby([lec[c] for c in clave]).shift(1, fill_value=False) & ((lec["valor"] - v2).abs() <= SALTO_MAX_C)
    lec["salto_imposible"] = salto & ~vuelta  # el pico se marca; la lectura que vuelve a lo normal no
    lec["hora_sin_zona"] = lec["hora_sin_zona"].fillna(False).astype(bool) if "hora_sin_zona" in lec else False
    dt = g["fecha_hora"].diff().dt.total_seconds() / 60
    intervalo = dt.groupby([lec[c] for c in clave]).transform("median")
    lec["silencio_min"] = dt.where(dt > intervalo * SILENCIO_INTERVALOS)
    lec["silencio"] = lec["silencio_min"].notna()  # la lectura que llega DESPUÉS del hueco
    return lec


def marcar_serie(lec: pd.DataFrame) -> pd.DataFrame:
    """AI-M01 para lecturas importadas (sin lote): columnas equipo, punto, zona, valor, fecha_hora, hora_sin_zona."""
    lec = lec.copy()
    lec["sin_dato"] = lec["valor"].isna()
    lec["imposible"] = lec["valor"].notna() & ((lec["valor"] < VALOR_MIN_FISICO) | (lec["valor"] > VALOR_MAX_FISICO))
    lec = _marcas_ai_m01(lec, ["punto", "equipo"])
    lec["anomala"] = lec["sin_dato"] | lec["imposible"] | lec["salto_imposible"]
    return lec


def cargar(engine):
    lotes = pd.read_sql("SELECT lot_id, tipo, fundo, fecha_creacion AS fecha_hora, resultado_rechazo, merma_real_pct FROM lote WHERE import_id IS NULL", engine)
    gen = pd.read_sql("SELECT padre, hijo, tipo FROM genealogia_lote WHERE import_id IS NULL", engine)
    ev = pd.read_sql("SELECT lot_id, etapa, ocurrido_en AS fecha_hora FROM evento_lote WHERE import_id IS NULL AND etapa IN ('E1','E6')", engine)
    lec = pd.read_sql("SELECT lot_id, equipo_id AS equipo, punto, valor_c AS valor, ocurrido_en AS fecha_hora, estado FROM lectura_temperatura WHERE import_id IS NULL AND lot_id IS NOT NULL", engine)
    for df in (lotes, ev, lec):
        df["fecha_hora"] = pd.to_datetime(df["fecha_hora"], utc=True)  # siempre con zona (UTC), venga de PostgreSQL o SQLite
    return lotes, gen, ev, lec


def variables_pallet(lotes, gen, ev, lec) -> pd.DataFrame:
    pallets = lotes[lotes["tipo"] == "PALLET"].copy()
    split = gen[gen["tipo"] == "SPLIT"].rename(columns={"padre": "proceso", "hijo": "lot_id"})[["proceso", "lot_id"]]
    merge = gen[gen["tipo"] == "MERGE"].rename(columns={"padre": "cosecha", "hijo": "proceso"})[["cosecha", "proceso"]]
    e1 = ev[ev["etapa"] == "E1"].rename(columns={"lot_id": "cosecha", "fecha_hora": "t_cosecha"})[["cosecha", "t_cosecha"]]
    corte = merge.merge(e1, on="cosecha").groupby("proceso")["t_cosecha"].min().reset_index()
    e6 = ev[ev["etapa"] == "E6"].rename(columns={"fecha_hora": "t_tunel"})[["lot_id", "t_tunel"]]
    t = split.merge(corte, on="proceso").merge(e6, on="lot_id", how="left")
    # Si el pallet aún no entra al túnel, se cuenta lo que lleva esperando hasta "ahora"
    ahora = max(ev["fecha_hora"].max(), lec["fecha_hora"].max() if len(lec) else ev["fecha_hora"].max())
    t["esperando_tunel"] = t["t_tunel"].isna()
    t["min_a_tunel"] = (t["t_tunel"].fillna(ahora) - t["t_cosecha"]).dt.total_seconds() / 60
    pallets = pallets.merge(t[["lot_id", "min_a_tunel", "esperando_tunel"]], on="lot_id", how="left")

    valida = lec[~lec["sin_dato"] & ~lec["imposible"]]
    cam = valida[valida["punto"] == "CAMARA"]
    agg = cam.groupby("lot_id")["valor"].agg(pulpa_media="mean").reset_index()
    fuera = cam[(cam["valor"] < PULPA_MIN) | (cam["valor"] > PULPA_MAX)].groupby("lot_id").size().rename("horas_fuera_rango")
    hcam = lec[lec["punto"] == "CAMARA"].groupby("lot_id").size().rename("horas_camara")
    ing = valida[valida["punto"] == "TUNEL"].groupby("lot_id")["valor"].first().rename("temp_ingreso_tunel")
    for s in (agg.set_index("lot_id"), fuera, hcam, ing):
        pallets = pallets.merge(s, left_on="lot_id", right_index=True, how="left")
    pallets["horas_fuera_rango"] = pallets["horas_fuera_rango"].fillna(0)
    pallets["horas_camara"] = pallets["horas_camara"].fillna(0)
    pallets["esperando_tunel"] = pallets["esperando_tunel"].fillna(False).astype(bool)
    pallets["pulpa_media"] = pallets["pulpa_media"].fillna(pallets["pulpa_media"].median())
    pallets["temp_ingreso_tunel"] = pallets["temp_ingreso_tunel"].fillna(pallets["temp_ingreso_tunel"].median())
    return pallets.reset_index(drop=True)
