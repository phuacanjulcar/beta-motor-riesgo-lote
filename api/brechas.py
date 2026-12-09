"""Fase 8 · Brechas: los 19 GAP del Gap Register (docs/gap_register.csv, índice B/C/D v0.3) con su pantalla, su indicador y su estado en la app.

Los IDs, nombres, prioridades y decisiones salen del CSV TAL CUAL (no se reescriben). La app solo agrega columnas propias:
pantalla que lo atiende, indicador calculado con los datos cargados y estado (atendida · con hallazgos · fuera del alcance · sin datos).
"""
import csv
import os

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api import dq, frio, indicadores
from api.models import ImportFila, Importacion, LecturaTemperatura, Lote

RUTA = os.path.join(os.path.dirname(__file__), "..", "docs", "gap_register.csv")
ESTADOS = ("atendida", "con hallazgos", "fuera del alcance", "sin datos")

# Fuera del alcance del prototipo (Fase 8): infraestructura (A03, T02, T03, T05, T07) o decisión del Board (B03)
FUERA = {
    "GAP-A03": "Infraestructura: la captura sin conexión es de la app móvil de campo, no de este prototipo.",
    "GAP-T02": "Infraestructura: el envío resiliente ante caída de red es de la red y los equipos de campo.",
    "GAP-T03": "Infraestructura: la segmentación IT/OT se verifica en la red de planta.",
    "GAP-T05": "Infraestructura: la identidad técnica y el acceso por rol de la plataforma. (El prototipo solo tiene un login de demo por rol.)",
    "GAP-T07": "Infraestructura: energía y enlace de los sitios de campo y planta.",
    "GAP-B03": "Decisión del Board: la designación del Data Steward y el catálogo (RD-05) no se resuelven en código.",
}
# GAP → pantallas que lo atienden (ruta, nombre). Se usa también para los encabezados «Brechas que atiende».
PANTALLAS = {
    "GAP-B01": [("/lotes", "Lotes")], "GAP-B02": [("/lotes", "Lotes (detalle)"), ("/etapas", "Etapas")],
    "GAP-B04": [("/cadena-de-frio", "Cadena de frío"), ("/alertas", "Alertas")], "GAP-B05": [("/merma-rechazo", "Merma y rechazo"), ("/panel", "Panel")],
    "GAP-D01": [("/lotes", "Lotes (detalle)")], "GAP-D02": [("/calidad-del-dato", "Calidad del dato"), ("/estado-calidad", "Estado de Calidad")],
    "GAP-D03": [("/calidad-del-dato", "Calidad del dato"), ("/estado-calidad", "Estado de Calidad")], "GAP-A01": [("/importar", "Importar")],
    "GAP-A02": [("/lotes", "Lotes (detalle)")], "GAP-T01": [("/cadena-de-frio", "Cadena de frío")], "GAP-T04": [("/calidad-del-dato", "Calidad del dato")],
    "GAP-T06": [("/cadena-de-frio", "Cadena de frío"), ("/importar", "Importar")], "GAP-T08": [("/importar", "Importar")],
}


def registro() -> list[dict]:
    """El índice tal cual: fila 1 = título, fila 2 = encabezados, desde la fila 3 un GAP por fila."""
    with open(RUTA, encoding="utf-8-sig", newline="") as f:
        filas = list(csv.reader(f))
    cab = filas[1]
    return [dict(zip(cab, r)) for r in filas[2:] if r and r[0].strip()]


def _ind(nombre, valor, meta, cumple, detalle, unidad=""):
    return dict(nombre=nombre, valor=valor, unidad=unidad, meta=meta, cumple=cumple, detalle=detalle)


def evaluar(s: Session) -> dict:
    ind = indicadores.todos(s)
    hay = ind["hay_importados"]
    d = dq.evaluar(s)
    por_regla = {r["regla"]: r for r in d["reglas"]}
    n_hall = lambda *rs: sum(por_regla[r]["hallazgos"] for r in rs)  # noqa: E731
    base = lambda x: x["importados"] if hay else x["sinteticos"]  # noqa: E731 — con datos importados se mide sobre ellos; si no, sobre los sintéticos
    donde = "datos importados" if hay else "datos sintéticos (no hay importaciones)"

    leidas = s.scalar(select(func.count()).select_from(ImportFila))
    no_cargadas = s.scalar(select(func.count()).select_from(ImportFila).where(ImportFila.estado == "NO_CARGADA"))
    n_import = s.scalar(select(func.count()).select_from(Importacion).where(Importacion.estado == "COMPLETADA"))
    lecturas = s.scalar(select(func.count()).select_from(LecturaTemperatura).where(LecturaTemperatura.import_id.is_not(None)))
    sin_zona = s.scalar(select(func.count()).select_from(LecturaTemperatura).where(LecturaTemperatura.hora_sin_zona))
    ev_sin_zona = sum(1 for f in s.scalars(select(ImportFila).where(ImportFila.hoja == "Eventos", ImportFila.estado.in_(("MARCADA", "NO_CARGADA")))) if
                      any("zona horaria" in h["detalle"] for h in f.hallazgos))
    ev_leidos = s.scalar(select(func.count()).select_from(ImportFila).where(ImportFila.hoja == "Eventos"))
    lotes = s.scalar(select(func.count()).select_from(Lote))
    pct = lambda n, t: round(100 * n / t, 2) if t else None  # noqa: E731

    sm01, sm02, sm03, sm06 = ind["SM-01"], base(ind["SM-02"]), base(ind["SM-03"]), ind["SM-06"]
    m02 = frio.estado_m02(s)
    gr07 = por_regla["GR-07"]["hallazgos"]
    t_ok, t_tot = (lecturas - sin_zona) + (ev_leidos - ev_sin_zona), lecturas + ev_leidos

    # GAP → (indicador, hay datos para evaluarlo)
    det = {
        "GAP-B01": (_ind("Lotes con lot_id válido y único (DQ-01)", 100.0 if not n_hall("DQ-01") else None, "100 %", n_hall("DQ-01") == 0,
                         f"{lotes} lotes; hallazgos DQ-01: {n_hall('DQ-01')}", "%"), lotes > 0),
        "GAP-B02": (_ind("SM-02 · Pallets con E1–E7 en su linaje (" + donde + ")", sm02["valor"], sm02["meta"], sm02["cumple"],
                         f"{sm02['completos']} de {sm02['pallets']} pallets", "%"), sm02["valor"] is not None),
        "GAP-B04": (_ind("GR-07 · Despachos de pallets retenidos sin excepción", gr07, "0", gr07 == 0,
                         "Excepciones registradas y alertas de frío cerradas con causa en Cadena de frío", ""), hay),
        "GAP-B05": (_ind("SM-06 · Mermas con etapa y tipo", sm06["valor"], sm06["meta"], sm06["cumple"], f"{sm06['completas']} de {sm06['mermas']} mermas", "%"),
                    sm06["valor"] is not None),
        "GAP-D01": (_ind("SM-03 · Lotes sin padre (" + donde + ")", sm03["valor"], sm03["meta"], sm03["cumple"],
                         f"{sm03['huerfanos']} huérfano(s) de {sm03['lotes']} lotes de proceso y pallet", "%"), sm03["valor"] is not None),
        "GAP-D02": (_ind("Eventos rechazados por DQ-03 / DQ-06", n_hall("DQ-03", "DQ-06"), "0", n_hall("DQ-03", "DQ-06") == 0,
                         "Evento sin rol, zona horaria, etapa o fuente, o con event_id duplicado", ""), hay),
        "GAP-D03": (_ind("Reglas de calidad del dato que cumplen", sum(1 for r in d["reglas"] if r["estado"] == "CUMPLE"),
                         f"{len(dq.REGLAS)} de {len(dq.REGLAS)}", all(r["estado"] == "CUMPLE" for r in d["reglas"]),
                         f"{d['total_hallazgos']} hallazgo(s) en total", f" de {len(dq.REGLAS)}"), hay),
        "GAP-A01": (_ind("Filas de la planilla aceptadas (cargadas o con marca)", pct(leidas - no_cargadas, leidas), "100 %", no_cargadas == 0,
                         f"{leidas - no_cargadas} de {leidas} filas; {no_cargadas} no cargadas (se reportan, no se borran)", "%"), leidas > 0),
        "GAP-A02": (_ind("SM-01 · Tiempo de reconstrucción del historial (peor de " + str(sm01["muestra"]) + " pallets)", sm01["valor"], sm01["meta"], sm01["cumple"],
                         f"Promedio {sm01['promedio_ms']} ms · {sm01['origen']}", " ms"), sm01["valor"] is not None),
        "GAP-T01": (_ind("Lecturas con equipo_id y hora con zona (UTC)", pct(lecturas - sin_zona, lecturas), "100 %", sin_zona == 0,
                         f"{sin_zona} de {lecturas} lecturas con hora sin zona (se supuso Lima [DE] y quedaron marcadas)", "%"), lecturas > 0),
        "GAP-T04": (_ind("Eventos y lecturas con hora con zona (reloj común)", pct(t_ok, t_tot), "100 %", t_ok == t_tot,
                         f"{t_tot - t_ok} con hora sin zona de {t_tot}", "%"), t_tot > 0),
        "GAP-T06": (_ind("Interfaces observables (API, importación, AI-M02)", 1 + (1 if n_import else 0) + (1 if m02["disponible"] else 0), "3 de 3",
                         bool(n_import) and bool(m02["disponible"]),
                         f"/salud · última importación: {'sí' if n_import else 'no'} · AI-M02: {'disponible' if m02['disponible'] else 'no disponible'}", " de 3"), True),
        "GAP-T08": (_ind("Importaciones por planilla completadas", n_import, "≥ 1", n_import >= 1,
                         "La plantilla puente se descarga y se importa; el register la marca «Defer» (condicionada)", ""), True),
    }
    items = []
    for g in registro():
        gid = g["ID"]
        if gid in FUERA:
            estado, indicador, motivo = "fuera del alcance", None, FUERA[gid]
        else:
            indicador, hay_datos = det[gid]
            motivo = None
            estado = "sin datos" if not hay_datos else ("atendida" if indicador["cumple"] else "con hallazgos")
        items.append(dict(
            id=gid, nombre=g["Nombre"], unidad_que_se_compara=g["Unidad que se compara"], prioridad=g["Prioridad"], decision=g["Decisión"],
            candidato_crc=g["Candidato → CRC"], fase=g["Fase"], registro=g["Registro con detalle"],  # ← del Gap Register, sin tocar
            estado_app=estado, motivo=motivo, indicador=indicador,
            pantallas=[dict(ruta=r, nombre=n) for r, n in PANTALLAS.get(gid, [])]))
    conteo = {e: sum(1 for i in items if i["estado_app"] == e) for e in ESTADOS}
    return dict(registro="docs/gap_register.csv · Gap Register consolidado B/C/D v0.3 (índice)", total=len(items), conteo=conteo, items=items,
                indicadores=ind, alcance_indicadores=donde)
