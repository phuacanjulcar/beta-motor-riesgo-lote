"""Fase 3 · Calidad del dato: DQ-01..DQ-07 y GR-07 (B1, B2, B3 · GAP-D02 evento y linaje · GAP-D03 gobierno del dato).

Solo LEE: evalúa los datos importados y devuelve hallazgos; nunca corrige, borra ni cambia un estado de Calidad (PR-06, regla 2).
Cada hallazgo trae: regla, objeto (DO-xx), hoja y fila del Excel, referencia (ID), detalle y estado de la fila.

De dónde sale cada regla:
- DQ-01, DQ-03, DQ-06: lo que impidió aceptar una fila al importar (import_fila) — la clave única de las tablas no deja guardar el duplicado.
- DQ-02: relaciones con un lote que no existe (import_fila) y lotes PROCESO/PALLET que quedaron sin padre.
- DQ-04, DQ-05: filas de Calidad y de Lecturas que se cargaron incompletas o con una marca (import_fila). DQ-05 se agrupa.
- DQ-07, GR-07: se calculan sobre la genealogía y los resultados de Calidad ya cargados (herencia de HOLD).
El «tramo sin lectura > 3 intervalos» de DQ-05 lo marca AI-M01 (SILENCIO, Fase 6): necesita la serie por sensor.
"""
from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from api.models import (EventoLote, ExcepcionOperativa, GenealogiaLote, ImportFila, Importacion, LecturaTemperatura, Lote,
                        ResultadoCalidad)

REGLAS = {
    "DQ-01": ("DO-01", "Cada lote tiene un lot_id único"),
    "DQ-02": ("DO-03", "Ningún SPLIT o MERGE deja un hijo sin padre, y todo lote PROCESO o PALLET tiene padre"),
    "DQ-03": ("DO-02", "Un evento se acepta solo con lote existente, hora con zona, etapa, rol y fuente"),
    "DQ-04": ("DO-04", "Un resultado de Calidad tiene estado, versión, aprobador de Calidad (STK-04) e instante"),
    "DQ-05": ("DO-05", "Una lectura tiene °C, zona horaria y equipo"),
    "DQ-06": ("DO-02", "No hay event_id duplicados"),
    "DQ-07": ("DO-04", "Todo descendiente de un lote en HOLD queda en HOLD hasta que Calidad decida"),
    "GR-07": ("DO-08", "Si se despacha un pallet retenido (HOLD), se registra una excepción operativa"),
}
HOJA_DE_REGLA = {"DQ-01": "Lotes", "DQ-02": "Genealogia", "DQ-03": "Eventos", "DQ-04": "Calidad", "DQ-05": "Lecturas", "DQ-06": "Eventos"}
OTRAS = "OTRAS"  # reglas de carga que no son DQ (formato, conflicto, estructura…)


def _filtro_import(columna, import_id):
    return columna == import_id if import_id else columna.is_not(None)


def _hallazgo(regla, hoja, fila, referencia, detalle, estado, fila_hasta=None, cantidad=1, objeto=None):
    return dict(regla=regla, objeto=objeto or REGLAS.get(regla, ("", ""))[0], hoja=hoja, fila=fila, fila_hasta=fila_hasta,
                cantidad=cantidad, referencia=referencia, detalle=detalle, estado=estado)


def _estado_fila(f: ImportFila) -> str:
    return "NO CARGADA" if f.estado == "NO_CARGADA" else "CARGADA CON MARCA"


def evaluar(s: Session, import_id: str | None = None) -> dict:
    """Evalúa DQ-01..DQ-07 y GR-07 sobre lo importado (todas las importaciones, o solo `import_id`)."""
    ids = [import_id] if import_id else list(s.scalars(select(Importacion.import_id).where(Importacion.estado == "COMPLETADA")))
    n_lotes = s.scalar(select(func.count()).select_from(Lote).where(_filtro_import(Lote.import_id, import_id))) if ids else 0
    n_filas = s.scalar(select(func.count()).select_from(ImportFila).where(ImportFila.import_id.in_(ids))) if ids else 0
    hallazgos: list[dict] = []

    # ---- reglas que salen de lo que se vio al importar: DQ-01, 02, 03, 04, 05, 06 (y otras reglas de carga)
    grupos05: dict[tuple, list[ImportFila]] = defaultdict(list)
    if ids:
        q = select(ImportFila).where(ImportFila.import_id.in_(ids), ImportFila.estado.in_(("MARCADA", "NO_CARGADA")))
        for f in s.scalars(q.order_by(ImportFila.hoja, ImportFila.fila)):
            for h in f.hallazgos:
                r = h["regla"]
                if HOJA_DE_REGLA.get(r) != f.hoja:
                    hallazgos.append(_hallazgo(OTRAS if r in ("CARGA", "T-STD-06", "T-STD-08", "GR-02", "SM-06", "CONFLICTO", "ESTRUCTURA")
                                               else r, f.hoja, f.fila, f.clave, f"[{r}] {h['detalle']}", _estado_fila(f),
                                               objeto=f.hoja))
                elif r == "DQ-05":
                    grupos05[(f.estado, h["detalle"][:48])].append(f)
                else:
                    hallazgos.append(_hallazgo(r, f.hoja, f.fila, f.clave, h["detalle"], _estado_fila(f)))
    for (estado, _), filas in grupos05.items():  # DQ-05: un grupo por tipo de problema, no una fila por lectura
        equipos = sorted({str(f.datos.get("equipo_id")) for f in filas if f.datos.get("equipo_id")})
        horas = sorted(str(f.datos.get("ocurrido_en")) for f in filas if f.datos.get("ocurrido_en"))
        detalle = next(h["detalle"] for h in filas[0].hallazgos if h["regla"] == "DQ-05")
        hallazgos.append(_hallazgo(
            "DQ-05", "Lecturas", filas[0].fila, f"{len(filas)} lecturas (de {filas[0].clave} a {filas[-1].clave})",
            f"{len(filas)} lecturas: {detalle} Equipos: {', '.join(equipos[:6])}{'…' if len(equipos) > 6 else ''}."
            + (f" Entre {horas[0]} y {horas[-1]}." if horas else ""),
            _estado_fila(filas[0]), fila_hasta=filas[-1].fila, cantidad=len(filas)))

    # ---- DQ-02: lotes PROCESO/PALLET sin padre (y que no estén ya señalados por su relación huérfana)
    if ids:
        con_padre = set(s.scalars(select(GenealogiaLote.hijo).where(_filtro_import(GenealogiaLote.import_id, import_id))))
        ya_senalados = {h["referencia"].split(">")[-1] for h in hallazgos if h["regla"] == "DQ-02" and h["referencia"] and ">" in h["referencia"]}
        sin_padre = [l for l in s.execute(select(Lote.lot_id, Lote.tipo, Lote.codigo_local).where(
            _filtro_import(Lote.import_id, import_id), Lote.tipo.in_(("PROCESO", "PALLET")))).all()
            if l.lot_id not in con_padre and l.lot_id not in ya_senalados]
        filas_lote = _filas(s, ids, "Lotes", [l.lot_id for l in sin_padre])
        for l in sin_padre:
            hallazgos.append(_hallazgo("DQ-02", "Lotes", filas_lote.get(l.lot_id), l.lot_id,
                                       f"El lote {l.tipo} {l.codigo_local or ''} no tiene ningún padre en la genealogía.", "CARGADA"))

    # ---- DQ-07 y GR-07: herencia de HOLD sobre la genealogía cargada
    if n_lotes:
        hallazgos += _herencia_hold(s, ids, import_id)

    orden = {r: i for i, r in enumerate(list(REGLAS) + [OTRAS])}
    hallazgos.sort(key=lambda h: (orden.get(h["regla"], 99), h["hoja"], h["fila"] or 0))
    por_regla = defaultdict(list)
    for h in hallazgos:
        por_regla[h["regla"]].append(h)
    reglas = []
    for regla, (objeto, texto) in REGLAS.items():
        hs = por_regla.get(regla, [])
        reglas.append(dict(regla=regla, objeto=objeto, texto=texto, hallazgos=len(hs), afectados=sum(h["cantidad"] for h in hs),
                           estado=("SIN_DATOS" if not n_filas else "CUMPLE" if not hs else "CON_HALLAZGOS")))
    if por_regla.get(OTRAS):
        reglas.append(dict(regla=OTRAS, objeto="—", texto="Otras reglas de carga (formato, conflicto, estructura, kg aportado…)",
                           hallazgos=len(por_regla[OTRAS]), afectados=len(por_regla[OTRAS]), estado="CON_HALLAZGOS"))
    return dict(alcance=dict(import_id=import_id, importaciones=len(ids), filas=n_filas, lotes=n_lotes),
                reglas=reglas, total_hallazgos=len(hallazgos), hallazgos=hallazgos)


def _filas(s: Session, ids, hoja, claves) -> dict:
    """clave → fila de Excel (para señalar dónde está el dato en el archivo)."""
    out, claves = {}, list(claves)
    for i in range(0, len(claves), 500):
        for clave, fila in s.execute(select(ImportFila.clave, ImportFila.fila).where(
                ImportFila.import_id.in_(ids), ImportFila.hoja == hoja, ImportFila.clave.in_(claves[i:i + 500]))):
            out[clave] = fila
    return out


def _herencia_hold(s: Session, ids, import_id) -> list[dict]:
    """DQ-07 y GR-07. Un lote tiene HOLD propio si su última decisión de STK-04 es HOLD. Un descendiente de un lote en HOLD sigue en HOLD
    mientras no tenga una decisión PROPIA de STK-04 posterior (GR-05, GR-06); una liberación de otro rol no lo libera."""
    hijos = defaultdict(list)
    for p, h in s.execute(select(GenealogiaLote.padre, GenealogiaLote.hijo).where(_filtro_import(GenealogiaLote.import_id, import_id))):
        hijos[p].append(h)
    decisiones = defaultdict(list)  # lot_id → [ResultadoCalidad]
    for r in s.scalars(select(ResultadoCalidad).where(_filtro_import(ResultadoCalidad.import_id, import_id))):
        decisiones[r.lot_id].append(r)

    def valida(r):  # decisión con autoridad de Calidad
        return r.decidido_rol == "STK-04" and r.decidido_en is not None

    def ultima_valida(lot):
        return max((r for r in decisiones.get(lot, []) if valida(r)), key=lambda r: (r.version, r.decidido_en), default=None)

    holds = {l: u for l in decisiones if (u := ultima_valida(l)) and u.estado == "HOLD"}
    hallazgos, retenido_efectivo = [], {}  # lot_id → lote HOLD del que hereda
    for origen, u in holds.items():
        retenido_efectivo.setdefault(origen, origen)
        pila, visto = list(hijos.get(origen, [])), set()
        while pila:
            d = pila.pop()
            if d in visto:
                continue
            visto.add(d)
            propia = ultima_valida(d)
            if propia is not None and propia.decidido_en > u.decidido_en:
                continue  # Calidad decidió después: ese lote (y lo que sigue) ya no hereda de este HOLD
            retenido_efectivo.setdefault(d, origen)
            indebida = [r for r in decisiones.get(d, []) if r.estado == "LIBERADO" and not valida(r)]  # liberación sin autoridad de Calidad
            if indebida:
                hallazgos.append(("DQ-07", d, origen, indebida[0]))
            pila.extend(hijos.get(d, []))

    out = []
    if hallazgos:
        filas_qa = _filas(s, ids, "Calidad", [r.qa_id for *_, r in hallazgos])
        info = {l.lot_id: l for l in s.scalars(select(Lote).where(Lote.lot_id.in_({x for _, d, o, _ in hallazgos for x in (d, o)})))}
        for _, d, origen, r in hallazgos:
            out.append(_hallazgo("DQ-07", "Calidad", filas_qa.get(r.qa_id), r.qa_id,
                                 f"El lote {_nombre(info.get(d), d)} desciende de {_nombre(info.get(origen), origen)}, que está en HOLD, "
                                 f"pero figura LIBERADO por {r.decidido_por or 'sin aprobador'}: solo una decisión posterior de STK-04 "
                                 "lo libera; el estado efectivo sigue siendo HOLD (heredado).", "CARGADA CON MARCA"))

    # GR-07: lote retenido (propio o heredado) que ya fue despachado (E7) sin excepción operativa registrada
    if retenido_efectivo:
        despachos = defaultdict(list)
        for e in s.scalars(select(EventoLote).where(_filtro_import(EventoLote.import_id, import_id), EventoLote.etapa == "E7",
                                                    EventoLote.lot_id.in_(list(retenido_efectivo)))):
            despachos[e.lot_id].append(e)
        con_excepcion = set(s.scalars(select(ExcepcionOperativa.lot_id).where(ExcepcionOperativa.lot_id.in_(list(despachos)))))
        pendientes = {l: es for l, es in despachos.items() if l not in con_excepcion}
        if pendientes:
            filas_ev = _filas(s, ids, "Eventos", [e.event_id for es in pendientes.values() for e in es])
            info = {l.lot_id: l for l in s.scalars(select(Lote).where(Lote.lot_id.in_(set(pendientes) | set(retenido_efectivo.values()))))}
            for lot, es in sorted(pendientes.items()):
                e = min(es, key=lambda x: x.ocurrido_en)
                origen = retenido_efectivo[lot]
                como = "HOLD propio" if origen == lot else f"HOLD heredado de {_nombre(info.get(origen), origen)}"
                out.append(_hallazgo("GR-07", "Eventos", filas_ev.get(e.event_id), e.event_id,
                                     f"El pallet {_nombre(info.get(lot), lot)} estaba retenido ({como}) y se despachó"
                                     f"{' en el contenedor ' + e.contenedor_id if e.contenedor_id else ''} el {e.ocurrido_en:%d/%m/%Y %H:%M} UTC "
                                     "sin una excepción operativa registrada (DO-08).", "CARGADA CON MARCA"))
    return out


def _nombre(l, lot_id):
    return f"{l.codigo_local} ({lot_id})" if l is not None and l.codigo_local else lot_id
