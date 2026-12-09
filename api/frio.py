"""Fase 6 · Cadena de frío: regla de umbral (siempre activa) + AI-M02 (anomalías, opcional) sobre las lecturas importadas.

- La REGLA DE UMBRAL es independiente de AI-M02: > 2,0 °C durante ≥ 15 min, SOLO en CÁMARA y CONTENEDOR (no en el túnel, donde la
  carga entra caliente). Si AI-M02 falla, la regla sigue y la pantalla dice «modelo no disponible».
- Ni la regla ni AI-M02 cambian el estado de Calidad ni ponen un lote en HOLD (PR-06): solo registran alertas DO-08 por punto
  (excepcion_operativa, origen REGLA / AI-M02) y puntajes (lectura_score).
- Solo se evalúan lecturas importadas (IF-03): los datos sintéticos siguen su propio camino (AI-M04 / Isolation Forest).
"""
from collections import defaultdict
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from api.models import EventoLote, ExcepcionOperativa, LecturaScore, LecturaTemperatura, Lote
from api.tiempo import ahora_utc
from ml import m02
from ml.features import marcar_serie

UMBRAL_C = 2.0  # [DE] del prompt: > 2,0 °C
MIN_UMBRAL = 15  # durante ≥ 15 min
ZONAS_UMBRAL = ("CAMARA", "CONTENEDOR")  # el túnel queda fuera a propósito
TIPO_UMBRAL, TIPO_ANOMALIA, TIPO_PREFRIO = "UMBRAL_TEMPERATURA", "ANOMALIA_SUGERIDA", "PREFRIO_LENTO"
ORIGENES_DERIVADOS = ("REGLA", "AI-M02")

METODO_M02 = "método estadístico robusto (mediana y MAD), no un modelo entrenado"
ESTADO_M02: dict = {"disponible": None, "version": m02.MODEL_VERSION, "metodo": METODO_M02, "error": None, "calculado_en": None}


def zona_de(punto: str, zona: str | None) -> str:
    if zona:
        return zona.upper()
    p = (punto or "").upper()
    return "TUNEL" if p.startswith("TUN") else "CONTENEDOR" if p.startswith("CONT") else "CAMARA"


def cargar(s: Session) -> pd.DataFrame:
    """Lecturas importadas con las marcas de AI-M01 (las marcas nunca cambian valor_c)."""
    filas = s.execute(select(LecturaTemperatura.punto, LecturaTemperatura.zona, LecturaTemperatura.equipo_id, LecturaTemperatura.valor_c,
                             LecturaTemperatura.ocurrido_en, LecturaTemperatura.hora_sin_zona)
                      .where(LecturaTemperatura.import_id.is_not(None))).all()
    df = pd.DataFrame(filas, columns=["punto", "zona", "equipo", "valor", "fecha_hora", "hora_sin_zona"])
    if df.empty:
        return df
    df["fecha_hora"] = pd.to_datetime(df["fecha_hora"], utc=True)
    df["zona"] = [zona_de(p, z) for p, z in zip(df["punto"], df["zona"])]
    return marcar_serie(df)


def paso_min(idx) -> float:
    d = pd.Series(idx).diff().dt.total_seconds().dropna() / 60
    return float(d.median()) if len(d) else 5.0


# ---------------------------------------------------------------- la regla de umbral (independiente de AI-M02)
def regla_umbral(x: pd.Series, paso: float) -> list[dict]:
    """Mediana de los sensores sanos > 2,0 °C durante ≥ 15 min seguidos. Cada lectura cubre `paso` minutos."""
    eps, inicio, alertado, picos = [], None, None, []
    ultimo_alto = None
    for t, v in x.items():
        if v > UMBRAL_C:
            inicio = inicio or t
            picos.append(v)
            ultimo_alto = t
            if alertado is None and (t - inicio).total_seconds() / 60 + paso >= MIN_UMBRAL:
                alertado = t
        else:
            if alertado is not None:
                eps.append(dict(inicio=inicio, alertado_en=alertado, fin=ultimo_alto, valor_max=max(picos)))
            inicio = alertado = None
            picos = []
    if alertado is not None:
        eps.append(dict(inicio=inicio, alertado_en=alertado, fin=None, valor_max=max(picos)))
    return eps


# ---------------------------------------------------------------- qué lotes estaban en el punto (eventos E6/E7)
def _segmentos(s: Session) -> list[dict]:
    evs = s.scalars(select(EventoLote).where(EventoLote.etapa.in_(("E6", "E7"))).order_by(EventoLote.ocurrido_en)).all()
    por_lote = defaultdict(list)
    for e in evs:
        marca = f"{e.punto or ''} {e.tipo_evento or ''}".upper()
        zona = "CONTENEDOR" if e.contenedor_id else "TUNEL" if "TUN" in marca else "CAMARA" if "CAM" in marca else None
        if zona:
            por_lote[e.lot_id].append((e.ocurrido_en, zona, f"CONT-{e.contenedor_id}" if e.contenedor_id else e.punto))
    out = []
    for lot, xs in por_lote.items():
        for i, (t, zona, punto) in enumerate(xs):
            out.append(dict(lot_id=lot, punto=punto, zona=zona, desde=t, hasta=xs[i + 1][0] if i + 1 < len(xs) else None))
    return out


def lotes_presentes(s: Session, punto: str, desde, hasta, segmentos=None) -> list[dict]:
    """Pallets que estaban en el punto durante el episodio, según sus eventos de túnel / cámara / contenedor."""
    segs = [g for g in (segmentos if segmentos is not None else _segmentos(s)) if g["punto"] == punto
            and g["desde"] <= hasta and (g["hasta"] is None or g["hasta"] >= desde)]
    lotes = {l.lot_id: l for l in s.scalars(select(Lote).where(Lote.lot_id.in_({g["lot_id"] for g in segs})))} if segs else {}
    return [dict(lot_id=g["lot_id"], codigo_local=lotes[g["lot_id"]].codigo_local, alias_id=lotes[g["lot_id"]].alias_id,
                 desde=g["desde"].isoformat(), hasta=g["hasta"].isoformat() if g["hasta"] else None)
            for g in sorted(segs, key=lambda g: g["desde"]) if g["lot_id"] in lotes]


# ---------------------------------------------------------------- orquestación
def _lima(t) -> str:
    return pd.Timestamp(t).tz_convert("America/Lima").strftime("%d/%m %H:%M")


def _py(t):
    return None if t is None else pd.Timestamp(t).to_pydatetime()


def recalcular(s: Session) -> dict:
    """Recalcula marcas, puntajes y alertas de cadena de frío. La regla de umbral corre SIEMPRE; AI-M02 puede fallar sin detenerla."""
    df = cargar(s)
    if df.empty:
        return dict(alertas=0, puntos=0, m02=ESTADO_M02)
    med = m02.mediana_por_instante(df)
    series = {(p, z): g.set_index("fecha_hora")["valor"].sort_index() for (p, z), g in med.groupby(["punto", "zona"])}
    segmentos = _segmentos(s)
    nuevas: dict[str, dict] = {}

    def alerta(pref, tipo, origen, punto, zona, ep, detalle, **extra):
        eid = f"{pref}-{punto}-{pd.Timestamp(ep['inicio']):%d%H%M}"[:30]
        nuevas[eid] = dict(excepcion_id=eid, tipo=tipo, origen=origen, punto=punto, zona=zona, lot_id=None, ocurrido_en=_py(ep["alertado_en"]),
                           inicio=_py(ep["inicio"]), fin=_py(ep.get("fin")), valor_max=ep.get("valor_max"), detalle=detalle[:300],
                           registrada_por="regla de umbral" if origen == "REGLA" else m02.MODEL_VERSION,
                           lotes_presentes=lotes_presentes(s, punto, ep["inicio"], ep.get("fin") or df["fecha_hora"].max(), segmentos), **extra)

    # 1) regla de umbral: cámara y contenedor, nunca el túnel
    umbrales = defaultdict(list)
    for (punto, zona), x in series.items():
        if zona in ZONAS_UMBRAL:
            for ep in regla_umbral(x, paso_min(x.index)):
                umbrales[punto].append(ep)
                alerta("UMBR", TIPO_UMBRAL, "REGLA", punto, zona, ep,
                       f"Regla de umbral: más de {UMBRAL_C:.1f} °C durante ≥ {MIN_UMBRAL} min en {punto} (desde {_lima(ep['inicio'])}, "
                       f"máximo {ep['valor_max']:.1f} °C; hora de Lima).")

    # 2) AI-M02, aislado: si falla, la regla de arriba ya quedó calculada
    scores, error = [], None
    try:
        tuneles = {}
        for (punto, zona), x in series.items():
            if zona == "TUNEL":
                tuneles[punto] = x
                continue
            p = m02.puntajes(x)
            scores += [dict(punto=punto, instante=_py(t), valor_c=float(r.valor), base_c=None if pd.isna(r.base) else float(r.base),
                            score=None if pd.isna(r.score) else float(r.score), model_version=m02.MODEL_VERSION) for t, r in p.iterrows()]
            for ep in m02.episodios_anomalia(p, paso_min(x.index)):
                anticipo = None
                for u in umbrales.get(punto, []):
                    d = (u["alertado_en"] - ep["alertado_en"]).total_seconds() / 60
                    if 0 < d <= 12 * 60 and (anticipo is None or d < anticipo):
                        anticipo = d
                alerta("ANOM", TIPO_ANOMALIA, "AI-M02", punto, zona, ep,
                       f"AI-M02 (método estadístico robusto) sugiere una anomalía en {punto} desde {_lima(ep['inicio'])} (hora de Lima): la temperatura se separa de su "
                       f"referencia previa ({ep['base']:.1f} °C) con puntaje {ep['score_max']:.1f}. Es una sugerencia; no cambia el estado de Calidad.",
                       model_version=m02.MODEL_VERSION)
        for c in m02.prefrio_lento(tuneles):
            ep = dict(inicio=c["inicio"], alertado_en=c["t90"], fin=None, valor_max=c["pico"])
            alerta("PREF", TIPO_PREFRIO, "AI-M02", c["punto"], "TUNEL", ep,
                   f"AI-M02 (método estadístico robusto) · pre-enfriamiento lento en {c['punto']}: la carga de {_lima(c['inicio'])} (hora de Lima) estaba a {c['a90']:.1f} °C a los "
                   f"{m02.MIN_PREFRIO} min; lo típico es {c['tipico']:.1f} °C (+{c['exceso']:.1f} °C).", model_version=m02.MODEL_VERSION)
        ESTADO_M02.update(disponible=True, error=None)
    except Exception as e:  # noqa: BLE001 — AI-M02 nunca detiene la regla
        scores, error = [], f"{type(e).__name__}: {e}"
        nuevas = {k: v for k, v in nuevas.items() if v["origen"] == "REGLA"}
        ESTADO_M02.update(disponible=False, error=error)
    ESTADO_M02["calculado_en"] = ahora_utc().isoformat()

    # ml_anticipo_min: la regla anota cuánto antes avisó AI-M02
    for k, v in list(nuevas.items()):
        if v["tipo"] == TIPO_UMBRAL:
            previos = [a["ocurrido_en"] for a in nuevas.values() if a["tipo"] == TIPO_ANOMALIA and a["punto"] == v["punto"]
                       and 0 < (v["ocurrido_en"] - a["ocurrido_en"]).total_seconds() <= 12 * 3600]
            if previos:
                v["ml_anticipo_min"] = round((v["ocurrido_en"] - min(previos)).total_seconds() / 60)

    # 3) guardar (derivado, se puede recalcular): conserva el estado de las alertas ya existentes (Fase 7 las cierra)
    existentes = {e.excepcion_id: e for e in s.scalars(select(ExcepcionOperativa).where(ExcepcionOperativa.origen.in_(ORIGENES_DERIVADOS)))}
    for eid, e in existentes.items():
        if eid not in nuevas and e.estado == "ABIERTA" and not (error and e.origen == "AI-M02"):
            s.delete(e)
    for eid, v in nuevas.items():
        e = existentes.get(eid)
        if e is None:
            s.add(ExcepcionOperativa(estado="ABIERTA", **v))
        else:
            for k, val in v.items():
                setattr(e, k, val)
    if not error:
        s.execute(delete(LecturaScore).where(LecturaScore.model_version == m02.MODEL_VERSION))
        for i in range(0, len(scores), 2000):
            s.execute(LecturaScore.__table__.insert(), scores[i:i + 2000])
    s.commit()
    return dict(alertas=len(nuevas), puntos=len(series), m02=dict(ESTADO_M02))


def estado_m02(s: Session) -> dict:
    """«modelo no disponible» si AI-M02 falló en el último cálculo (o si nunca produjo puntajes)."""
    e = dict(ESTADO_M02)
    if e["disponible"] is None:
        e["disponible"] = bool(s.scalar(select(LecturaScore.id).limit(1)))
    return e
