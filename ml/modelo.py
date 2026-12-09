"""Entrenamiento, comparación de modelos, explicación SHAP y guardado de predicciones."""
from collections import Counter

import numpy as np
import pandas as pd
import shap
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import mean_absolute_error, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from api.models import Alerta, DecisionCalidad, ModeloVersion, Prediccion
from api.tiempo import ahora_utc
from ml import anomalias
from ml.features import FEATURES, cargar, marcar_lecturas, variables_pallet

UMBRAL_ROJO = 0.25
UMBRAL_AMARILLO = 0.08
MIN_HISTORICO = 40  # pallets con resultado conocido necesarios para entrenar (mitad en prueba, con ambas clases)
TIPOS_DATO = ("VALOR_IMPOSIBLE", "SENSOR_PEGADO", "SIN_LECTURA", "ATIPICO")


def semaforo(p: float) -> str:
    return "ROJO" if p >= UMBRAL_ROJO else "AMARILLO" if p >= UMBRAL_AMARILLO else "VERDE"


def _n(x, d=0):
    return f"{x:.{d}f}".replace(".", ",")


def frase(feat: str, v: float, sube: bool, esperando: bool = False) -> str:
    """Traduce una variable y el sentido de su efecto a una frase simple en español."""
    if feat == "min_a_tunel" and esperando:
        return f"Lleva {_n(v)} min esperando el túnel (umbral 45 min)"
    if feat == "min_a_tunel":
        return f"Esperó {_n(v)} min antes del túnel (umbral 45 min)" if sube else f"Llegó al túnel en {_n(v)} min (dentro de 45 min)"
    if feat == "pulpa_media":
        return (f"Pulpa promedio de {_n(v, 1)} °C en cámara (objetivo -0,5 a 0,5 °C)" if sube
                else f"Pulpa en rango objetivo ({_n(v, 1)} °C)")
    if feat == "horas_fuera_rango":
        return f"{_n(v)} h con pulpa fuera de rango en cámara" if sube else f"Solo {_n(v)} h con pulpa fuera de rango"
    if feat == "temp_ingreso_tunel":
        return f"La fruta entró caliente al túnel ({_n(v, 1)} °C)" if sube else f"Temperatura de ingreso al túnel normal ({_n(v, 1)} °C)"
    if feat == "horas_camara":
        return f"Estuvo {_n(v)} h en cámara antes del despacho" if sube else f"Despacho oportuno ({_n(v)} h en cámara)"
    return feat


def _metricas_negocio(y, p):
    avisa = np.array([semaforo(x) != "VERDE" for x in p])
    y = np.asarray(y).astype(bool)
    n_pos = int(y.sum())
    tp = int((avisa & y).sum())
    fp = int((avisa & ~y).sum())
    return dict(
        auc=round(float(roc_auc_score(y, p)), 3),
        rechazados_en_prueba=n_pos,
        avisados_de_10=round(10 * tp / n_pos, 1) if n_pos else None,
        falsas_alarmas_por_100=round(100 * fp / len(y), 1),
    )


def recalcular(session: Session) -> dict:
    engine = session.get_bind()
    lotes, gen, ev, lec = cargar(engine)
    # Fase 0: base vacía o histórico insuficiente → no se entrena (antes fallaba con quantile sobre un histórico vacío)
    resultados = lotes.loc[lotes["tipo"] == "PALLET", "resultado_rechazo"].dropna()
    if len(resultados) < MIN_HISTORICO or resultados.nunique() < 2 or lec.empty:
        return dict(sin_historico=True, datos_sinteticos=True, pallets_con_resultado=int(len(resultados)),
                    minimo_requerido=MIN_HISTORICO, mensaje="Sin histórico suficiente para entrenar el modelo.")
    lec = marcar_lecturas(lec)
    df = variables_pallet(lotes, gen, ev, lec)

    # --- Entrenamiento con separación por fecha (75 % más antiguo entrena, 25 % más reciente prueba)
    hist = df[df["resultado_rechazo"].notna()].sort_values("fecha_hora")
    corte = hist["fecha_hora"].quantile(0.75)
    tr, te = hist[hist["fecha_hora"] <= corte], hist[hist["fecha_hora"] > corte]
    Xtr, Xte = tr[FEATURES].values, te[FEATURES].values
    ytr, yte = tr["resultado_rechazo"].astype(int).values, te["resultado_rechazo"].astype(int).values

    candidatos = {
        "Regresión logística": make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)),
        "Random Forest": RandomForestClassifier(n_estimators=300, max_depth=6, min_samples_leaf=5, random_state=42, n_jobs=-1),
    }
    comparacion = {}
    for nombre, m in candidatos.items():
        m.fit(Xtr, ytr)
        comparacion[nombre] = _metricas_negocio(yte, m.predict_proba(Xte)[:, 1])
    elegido = max(comparacion, key=lambda k: comparacion[k]["auc"])
    clf = candidatos[elegido]

    regs = {
        "Regresión lineal (Ridge)": make_pipeline(StandardScaler(), Ridge()),
        "Random Forest": RandomForestRegressor(n_estimators=300, max_depth=8, min_samples_leaf=5, random_state=42, n_jobs=-1),
    }
    mae = {}
    for nombre, m in regs.items():
        m.fit(Xtr, tr["merma_real_pct"].values)
        mae[nombre] = round(float(mean_absolute_error(te["merma_real_pct"].values, m.predict(Xte))), 3)
    reg_elegido = min(mae, key=mae.get)
    reg = regs[reg_elegido]

    # --- Predicción + SHAP para todos los pallets
    X = df[FEATURES].values
    prob = clf.predict_proba(X)[:, 1]
    merma = np.clip(reg.predict(X), 0, None)
    if elegido == "Random Forest":
        sv = shap.TreeExplainer(clf).shap_values(X)
        sv = sv[1] if isinstance(sv, list) else (sv[:, :, 1] if np.ndim(sv) == 3 else sv)
    else:
        scaler, lr = clf.named_steps["standardscaler"], clf.named_steps["logisticregression"]
        Xs_tr = scaler.transform(Xtr)
        sv = shap.LinearExplainer(lr, Xs_tr).shap_values(scaler.transform(X))

    ahora = ahora_utc()
    ahora_datos = lec["fecha_hora"].max().to_pydatetime()  # "ahora" de la demo según los datos
    filas = []
    for i, r in df.iterrows():
        # En lotes en riesgo se priorizan las razones que SUBEN el riesgo; en verdes, las de mayor peso
        if prob[i] >= UMBRAL_AMARILLO:
            orden = sorted(range(len(FEATURES)), key=lambda j: (sv[i][j] <= 0, -abs(sv[i][j])))[:3]
        else:
            orden = np.argsort(-np.abs(sv[i]))[:3]
        if r["esperando_tunel"]:  # sin túnel no hay lecturas: solo se explica la espera
            orden = [FEATURES.index("min_a_tunel")]
        razones = [dict(variable=FEATURES[j], texto=frase(FEATURES[j], float(r[FEATURES[j]]), sv[i][j] > 0, bool(r["esperando_tunel"])),
                        efecto="sube" if sv[i][j] > 0 else "baja", shap=round(float(sv[i][j]), 4)) for j in orden]
        if r["esperando_tunel"]:
            razones.append(dict(variable="sin_lecturas", texto="Aún no hay lecturas de pulpa: todavía no entra al túnel",
                                efecto="info", shap=0.0))
        filas.append(dict(lot_id=r["lot_id"], prob_rechazo=round(float(prob[i]), 4), merma_pct=round(float(merma[i]), 3),
                          semaforo=semaforo(prob[i]), razones=razones,
                          variables={f: round(float(r[f]), 2) for f in FEATURES}, modelo=elegido, fecha_calculo=ahora))
    session.execute(delete(Prediccion))
    session.execute(insert(Prediccion), filas)

    # --- Alertas: se conservan las que ya tienen decisión de Calidad
    con_decision = select(DecisionCalidad.alerta_id)
    session.execute(delete(Alerta).where(Alerta.alerta_id.not_in(con_decision)))
    existentes = {(a, t) for a, t in session.execute(select(Alerta.lot_id, Alerta.tipo))}
    nuevas = anomalias.detectar(lec)
    for f in filas:
        if f["semaforo"] == "ROJO":
            nuevas.append(dict(lot_id=f["lot_id"], tipo="RIESGO_ALTO", origen="MODELO", fecha_hora=ahora_datos,
                               descripcion=f"Riesgo alto de rechazo ({_n(100 * f['prob_rechazo'])} %). "
                                           f"Razón principal: {f['razones'][0]['texto']}."))
    nuevas = [dict(a, fecha_hora=pd.Timestamp(a["fecha_hora"]).to_pydatetime(), estado="ABIERTA")
              for a in nuevas if (a["lot_id"], a["tipo"]) not in existentes]
    if nuevas:
        session.execute(insert(Alerta), nuevas)

    metricas = dict(
        fecha=ahora.isoformat(timespec="seconds"),
        datos_sinteticos=True,
        modelo_elegido=elegido,
        criterio="Mayor AUC en el periodo de prueba (lotes más recientes)",
        comparacion=comparacion,
        merma=dict(modelo_elegido=reg_elegido, error_medio_pp=mae[reg_elegido], comparacion=mae),
        entrenamiento=dict(lotes=len(tr), desde=str(tr["fecha_hora"].min().date()), hasta=str(tr["fecha_hora"].max().date())),
        prueba=dict(lotes=len(te), desde=str(te["fecha_hora"].min().date()), hasta=str(te["fecha_hora"].max().date())),
        umbrales=dict(rojo=UMBRAL_ROJO, amarillo=UMBRAL_AMARILLO),
        variables=FEATURES,
        alertas_dato=dict(Counter(a["tipo"] for a in nuevas if a["tipo"] in TIPOS_DATO)),
    )
    session.execute(insert(ModeloVersion), [dict(fecha=ahora, metricas=metricas)])
    session.commit()
    return metricas
