"""AI-M02 (AC-07) · anomalías de cadena de frío por punto. Servicio independiente de la regla de umbral.

HEURÍSTICO DECLARADO (no es aprendizaje profundo ni se entrena con etiquetas): estadística robusta sobre la serie de cada punto.
- CÁMARA y CONTENEDOR: puntaje = desviación robusta (z con mediana y MAD) de la mediana de los sensores sanos respecto a la
  referencia PREVIA del propio punto (todo lo anterior a 60 min atrás). Anomalía = z ≥ 3 durante 3 lecturas seguidas.
- TÚNEL: no se usa puntaje de nivel (cada carga entra a temperatura de campo); se vigila el PREFRIO_LENTO: la curva de enfriamiento de
  cada carga se compara con la mediana de las demás cargas.
AI-M02 solo SUGIERE (ANOMALIA_SUGERIDA, DO-08): no pone ningún lote en HOLD ni toca el estado de Calidad (PR-06).
"""
import numpy as np
import pandas as pd

MODEL_VERSION = "AI-M02-robusto-v1"
MIN_HISTORIA = 24  # lecturas previas necesarias para fiarse de la referencia
REZAGO_MIN = 60  # la referencia no incluye la última hora (para no absorber una deriva en curso)
SIGMA_MIN = 0.08  # °C: piso de la dispersión (resolución del sensor)
Z_ALERTA, Z_CIERRE, LECTURAS_SEGUIDAS = 3.0, 2.0, 3
# pre-enfriamiento (túnel)
SALTO_CARGA_C = 4.0  # una carga nueva: la mediana sube ≥ 4 °C entre dos lecturas
MIN_PREFRIO = 90  # a los 90 min de la carga se compara con la curva de las demás
EXCESO_PREFRIO_C = 2.0  # lenta si a esos 90 min está ≥ 2 °C por encima de lo típico
MIN_CARGAS = 3


class M02NoDisponible(Exception):
    pass


def mediana_por_instante(lec: pd.DataFrame) -> pd.DataFrame:
    """Mediana de los sensores sanos de cada punto por instante (un sensor suelto con una falla no mueve el puntaje).
    lec: punto, zona, fecha_hora, valor, anomala. Devuelve punto, zona, fecha_hora, valor."""
    sanas = lec[~lec["anomala"] & lec["valor"].notna()]
    return sanas.groupby(["punto", "zona", "fecha_hora"], as_index=False)["valor"].median()


def puntajes(x: pd.Series) -> pd.DataFrame:
    """x: serie (índice = instante, UTC) de un punto. Devuelve valor, base, sigma y score por instante."""
    filas = []
    for t, v in x.items():
        previo = x[x.index <= t - pd.Timedelta(minutes=REZAGO_MIN)]
        if len(previo) < MIN_HISTORIA:
            filas.append((t, v, np.nan, np.nan, np.nan))
            continue
        mu = float(previo.median())
        sigma = max(1.4826 * float(np.median(np.abs(previo - mu))), SIGMA_MIN)
        filas.append((t, v, mu, sigma, (v - mu) / sigma))
    return pd.DataFrame(filas, columns=["instante", "valor", "base", "sigma", "score"]).set_index("instante")


def episodios_anomalia(p: pd.DataFrame, paso_min: float) -> list[dict]:
    """Episodios: empiezan cuando z ≥ 3 en 3 lecturas seguidas (se avisa en la tercera) y cierran con 3 lecturas con z < 2."""
    eps, i, n = [], 0, len(p)
    z = p["score"].to_numpy()
    idx = p.index
    while i < n:
        if not np.isnan(z[i]) and z[i] >= Z_ALERTA and i + LECTURAS_SEGUIDAS <= n and all(
                not np.isnan(k) and k >= Z_ALERTA for k in z[i:i + LECTURAS_SEGUIDAS]):
            j, calmas = i + LECTURAS_SEGUIDAS, 0
            while j < n and calmas < LECTURAS_SEGUIDAS:
                calmas = calmas + 1 if (not np.isnan(z[j]) and z[j] < Z_CIERRE) else 0
                j += 1
            cerrado = calmas >= LECTURAS_SEGUIDAS
            ultimo = idx[j - calmas - 1] if cerrado else idx[-1]
            seg = p.iloc[i:j - calmas if cerrado else n]
            eps.append(dict(inicio=idx[i], alertado_en=idx[i + LECTURAS_SEGUIDAS - 1], fin=ultimo if cerrado else None,
                            valor_max=float(seg["valor"].max()), score_max=float(seg["score"].max()), base=float(p["base"].iloc[i])))
            i = j
        else:
            i += 1
    return eps


def prefrio_lento(x_por_punto: dict[str, pd.Series]) -> list[dict]:
    """x_por_punto: punto de TÚNEL → serie mediana. Detecta cargas (subidas ≥ 4 °C) y compara su enfriamiento a los 90 min."""
    cargas = []
    for punto, x in x_por_punto.items():
        d = x.diff()
        sube = d[d >= SALTO_CARGA_C].index
        for k, t0 in enumerate(sube):
            t_fin = sube[k + 1] if k + 1 < len(sube) else None
            pico = x.loc[t0:(t_fin - pd.Timedelta(minutes=1)) if t_fin is not None else None]
            if not len(pico):
                continue
            t90 = t0 + pd.Timedelta(minutes=MIN_PREFRIO)
            ventana = pico[(pico.index >= t90 - pd.Timedelta(minutes=5)) & (pico.index <= t90 + pd.Timedelta(minutes=5))]
            if t_fin is not None and t_fin < t90 or not len(ventana):
                continue  # la carga siguiente llegó antes, o no hay datos a los 90 min: no se evalúa
            cargas.append(dict(punto=punto, inicio=t0, pico=float(pico.iloc[:3].max()), a90=float(ventana.mean()), t90=t90))
    if len(cargas) < MIN_CARGAS:
        return []
    tipico = float(np.median([c["a90"] for c in cargas]))
    return [dict(c, tipico=tipico, exceso=c["a90"] - tipico) for c in cargas if c["a90"] - tipico >= EXCESO_PREFRIO_C]
