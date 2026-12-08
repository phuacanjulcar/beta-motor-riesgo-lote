"""Detección de datos no confiables: reglas simples + Isolation Forest."""
import pandas as pd
from sklearn.ensemble import IsolationForest


def _f(x):
    return f"{x:.1f}".replace(".", ",")


def detectar(lec: pd.DataFrame) -> list[dict]:
    """lec ya marcado con features.marcar_lecturas. Devuelve alertas (una por lote y tipo)."""
    alertas = []
    for lot, g in lec[lec["imposible"]].groupby("lot_id"):
        r = g.iloc[0]
        alertas.append(dict(lot_id=lot, tipo="VALOR_IMPOSIBLE", origen="REGLA", fecha_hora=r["fecha_hora"],
                            descripcion=f"Dato no confiable: lectura imposible de {_f(r['valor'])} °C en {r['equipo']} "
                                        f"({len(g)} lectura(s)). Revisar sensor."))
    for lot, g in lec[lec["pegado"]].groupby("lot_id"):
        r = g.iloc[0]
        alertas.append(dict(lot_id=lot, tipo="SENSOR_PEGADO", origen="REGLA", fecha_hora=r["fecha_hora"],
                            descripcion=f"Dato no confiable: el sensor {r['equipo']} repite {_f(r['valor'])} °C durante {len(g)} h seguidas."))
    for lot, g in lec[lec["hueco"]].groupby("lot_id"):
        r = g.iloc[0]
        alertas.append(dict(lot_id=lot, tipo="SIN_LECTURA", origen="REGLA", fecha_hora=r["fecha_hora"],
                            descripcion=f"Dato no confiable: tramo de {len(g)} h sin lectura en {r['equipo']}."))

    # Isolation Forest sobre el comportamiento de la señal (no sobre el nivel de temperatura)
    frio = lec[lec["punto"] != "TUNEL"].copy()
    frio["diff"] = frio.groupby("lot_id")["valor"].diff()
    feats = frio.groupby("lot_id").agg(
        frac_repetidos=("diff", lambda d: float((d == 0).mean())),
        max_salto=("diff", lambda d: float(d.abs().max()) if d.notna().any() else 0.0),
        std_salto=("diff", lambda d: float(d.std()) if d.notna().sum() > 1 else 0.0),
        frac_sin_dato=("sin_dato", "mean"),
    ).fillna(0)
    # Se entrena sobre los pallets que las reglas no marcaron, para hallar casos más sutiles
    ya = {a["lot_id"] for a in alertas}
    resto = feats[~feats.index.isin(ya)]
    iso = IsolationForest(n_estimators=200, contamination=0.02, random_state=42).fit(resto)
    raros = resto.index[iso.predict(resto) == -1]
    for lot in raros:
        g = frio[frio["lot_id"] == lot]
        alertas.append(dict(lot_id=lot, tipo="ATIPICO", origen="ISOLATION_FOREST", fecha_hora=g["fecha_hora"].iloc[0],
                            descripcion="Dato no confiable: la señal de temperatura se comporta distinto a la de los demás "
                                        "pallets (saltos o repeticiones inusuales)."))
    return alertas
