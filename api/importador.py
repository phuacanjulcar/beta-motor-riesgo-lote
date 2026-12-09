"""Fase 2 · Importador de la plantilla de captura diaria (A1, A6, G1 · GAP-A01 intercambio por planillas · GAP-T08 planillas puente).

Principios (reglas no negociables):
- Los datos de origen NUNCA se borran ni se corrigen en silencio: TODA fila leída queda en `import_fila` con sus valores
  originales y sus hallazgos (estado CARGADA | MARCADA | YA_EXISTIA | NO_CARGADA).
- Una fila pasa a las tablas del dominio (DO-01..DO-08) si cumple las restricciones duras (clave única, lote existente, hora con
  zona donde la regla lo exige…). Si no, queda solo en `import_fila` como NO_CARGADA con su regla (DQ-02, DQ-03, DQ-06…).
  Las fallas blandas (p. ej. decisión de Calidad por un rol que no es STK-04) se cargan MARCADAS: el sistema las muestra, no las arregla.
- Idempotente: el mismo archivo (huella sha256) no se vuelve a cargar; una fila ya existente e idéntica se omite; si existe y es
  distinta NO se sobrescribe: se marca como conflicto.
- Esta fase solo marca lo que impide o ensucia la carga. La evaluación completa de DQ-01..DQ-07 y GR-07 es la Fase 3 (dq.py).
"""
import csv
import hashlib
import io
import os
import re
import unicodedata
from collections import Counter
from datetime import date, datetime

from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session

from api.ids import es_lot_id, ulid
from api.models import (CodigoSinVincular, Contenedor, EventoLote, ExcepcionOperativa, GenealogiaLote, ImportFila, Importacion,
                        LecturaTemperatura, Lote, ResultadoCalidad)
from api.tiempo import LIMA, UTC, ahora_utc

# hoja → (objeto de datos, columnas de la plantilla, columnas sin las cuales la hoja no se puede leer)
HOJAS = {
    "Lotes": ("DO-01", ["lot_id", "tipo_lote", "codigo_local", "fundo", "planta", "variedad", "fecha_creacion", "kg", "n_jabas",
                        "fuente", "registrado_por"], ["lot_id", "tipo_lote", "fecha_creacion"]),
    "Eventos": ("DO-02", ["event_id", "lot_id", "etapa", "tipo_evento", "ocurrido_en", "registrado_en", "punto", "contenedor_id",
                          "rol_responsable", "fuente", "merma_kg", "tipo_merma"], ["event_id", "lot_id", "etapa", "ocurrido_en"]),
    "Genealogia": ("DO-03", ["padre_lot_id", "hijo_lot_id", "tipo", "event_id", "kg_aportado"], ["padre_lot_id", "hijo_lot_id", "tipo"]),
    "Calidad": ("DO-04", ["qa_id", "lot_id", "estado", "version", "decidido_en", "decidido_por", "brix", "firmeza_g_mm",
                          "observacion"], ["qa_id", "lot_id", "estado", "version"]),
    "Lecturas": ("DO-05", ["reading_id", "equipo_id", "punto", "tipo_equipo", "valor_c", "ocurrido_en", "zona", "contenedor_id"],
                 ["reading_id", "equipo_id", "valor_c", "ocurrido_en"]),
    "Contenedores": ("DO-06", ["contenedor_id", "planta", "booking", "destino", "fecha_despacho", "termoregistros"],
                     ["contenedor_id", "fecha_despacho"]),
    "CodigosSinVincular": ("DO-07 (candidatos)", ["codigo_local", "fuente", "fundo", "variedad", "fecha", "kg", "observacion"],
                           ["codigo_local"]),
    "Excepciones": ("DO-08", ["excepcion_id", "tipo", "lot_id", "punto", "ocurrido_en", "registrada_por", "estado", "detalle"],
                    ["excepcion_id", "tipo", "ocurrido_en"]),
}
ORDEN_CARGA = ["Contenedores", "Lotes", "Eventos", "Genealogia", "Calidad", "Lecturas", "Excepciones", "CodigosSinVincular"]
TIPOS_LOTE = {"COSECHA", "PROCESO", "PALLET"}
ETAPAS = {f"E{i}" for i in range(1, 8)}
ESTADOS_CALIDAD = {"PENDIENTE", "HOLD", "LIBERADO", "RECHAZADO"}
ZONAS = {"TUNEL", "CAMARA", "CONTENEDOR"}
MAX_BYTES = 25 * 1024 * 1024
FUENTE_RE = re.compile(r"^\s*((?:SRC|APP)-\d{1,2})\b")


class ErrorImportacion(Exception):
    """El archivo no se puede leer (formato, tamaño…). El endpoint lo traduce a 422, nunca a 500."""


# ----------------------------------------------------------------------------- lectura de celdas
def _norm(texto) -> str:
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[\s\-]+", "_", t.strip().casefold())


def _celda(v):
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


def _json(v):
    return v.isoformat() if isinstance(v, (datetime, date)) else v


def _num(v):
    """float, o None si no hay valor; ValueError si no es un número."""
    if v is None:
        return None
    if isinstance(v, bool):
        raise ValueError(v)
    if isinstance(v, (int, float)):
        return float(v)
    return float(str(v).replace(",", ".").strip())


def _ts(v):
    """(instante UTC con zona | None, clase): ok · sin_zona (se supone hora de Lima [DE]) · vacio · invalido."""
    if v is None:
        return None, "vacio"
    if isinstance(v, datetime):
        dt = v
    elif isinstance(v, date):
        dt = datetime(v.year, v.month, v.day)
    else:
        try:
            dt = datetime.fromisoformat(str(v).strip().replace("Z", "+00:00"))
        except ValueError:
            return None, "invalido"
    if dt.tzinfo is None:
        return dt.replace(tzinfo=LIMA).astimezone(UTC), "sin_zona"
    return dt.astimezone(UTC), "ok"


def _fuente(v):
    """Código de la fuente (SRC-01…, APP-05…): 'SRC-02 Excel de recepción (APP-02)' → 'SRC-02'. Lo original queda en import_fila."""
    if v is None:
        return None, False
    m = FUENTE_RE.match(str(v))
    return (m.group(1), True) if m else (str(v)[:10], False)


def _fecha(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v).strip()[:10])


def _leer_hojas(archivos: list[tuple[str, bytes]]):
    """→ ({hoja: {'fila_titulos': n, 'filas': [(n_fila, {columna: valor})]}}, hojas_ignoradas, estructura[hallazgos])."""
    crudas = {}  # nombre original → lista de filas (listas)
    if len(archivos) == 1 and archivos[0][1][:2] == b"PK":
        from openpyxl import load_workbook
        try:
            wb = load_workbook(io.BytesIO(archivos[0][1]), read_only=True, data_only=True)
        except Exception as e:  # zip dañado, no es un xlsx, etc.
            raise ErrorImportacion(f"No se pudo abrir el Excel: {type(e).__name__}") from e
        for ws in wb.worksheets:
            ws.reset_dimensions()  # no confiar en la dimensión declarada por el programa que creó el archivo
            crudas[ws.title] = [list(r) for r in ws.iter_rows(values_only=True)]
    else:
        for nombre, contenido in archivos:
            if not nombre.lower().endswith(".csv"):
                raise ErrorImportacion(f"'{nombre}': se acepta un .xlsx o uno o más .csv (un CSV por hoja, con el nombre de la hoja)")
            try:
                texto = contenido.decode("utf-8-sig")
            except UnicodeDecodeError:
                texto = contenido.decode("latin-1")
            sep = ";" if texto[:2000].count(";") > texto[:2000].count(",") else ","
            crudas[os.path.splitext(os.path.basename(nombre))[0]] = [list(r) for r in csv.reader(io.StringIO(texto), delimiter=sep)]

    canon = {_norm(h): h for h in HOJAS}
    hojas, ignoradas, estructura = {}, [], []
    for nombre, filas in crudas.items():
        hoja = canon.get(_norm(nombre))
        if not hoja:
            ignoradas.append(nombre)  # p. ej. "Instrucciones"
            continue
        _, columnas, minimas = HOJAS[hoja]
        titulos = None
        for i, fila in enumerate(filas[:6]):  # fila 1 = descripción del objeto DO-xx; fila 2 = encabezados (se tolera otra posición)
            nombres = {_norm(c) for c in fila if c is not None}
            if {_norm(c) for c in minimas} <= nombres:
                titulos = i
                break
        if titulos is None:
            estructura.append(dict(hoja=hoja, regla="ESTRUCTURA", detalle=f"No se encontraron los encabezados mínimos {minimas} "
                                                                           "en las primeras filas: la hoja no se leyó."))
            continue
        cols = {j: next((c for c in columnas if _norm(c) == _norm(t)), t) for j, t in enumerate(filas[titulos]) if t is not None}
        datos = []
        for n, fila in enumerate(filas[titulos + 1:], start=titulos + 2):
            valores = {cols[j]: _celda(fila[j]) for j in cols if j < len(fila)}
            if all(v is None for v in valores.values()):
                continue  # fila vacía
            datos.append((n, valores))
        hojas[hoja] = dict(fila_titulos=titulos + 1, filas=datos)
    return hojas, ignoradas, estructura


# ----------------------------------------------------------------------------- importador
def _chunks(xs, n=500):
    xs = list(xs)
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


class _Carga:
    def __init__(self, s: Session, import_id: str):
        self.s, self.import_id = s, import_id
        self.filas: list[dict] = []  # → import_fila
        self.nuevo: dict[str, list[dict]] = {k: [] for k in ("contenedor", "lote", "evento", "gen", "calidad", "lectura",
                                                             "excepcion", "codigo")}
        self.cont_ok: set[str] = set()
        self.lotes_ok: dict[str, tuple] = {}  # lot_id → (tipo, fundo, variedad, fecha, kg, codigo_local)
        self.eventos_ok: dict[str, tuple] = {}
        self.gen_ok: set[tuple] = set()
        self.adyacencia: dict[str, set[str]] = {}

    # --- registro de filas
    def reg(self, hoja, n, clave, datos, hallazgos, existia=False):
        bloquea = any(h["bloquea"] for h in hallazgos)
        estado = "NO_CARGADA" if bloquea else "YA_EXISTIA" if existia else "MARCADA" if hallazgos else "CARGADA"
        self.filas.append(dict(import_id=self.import_id, hoja=hoja, fila=n, clave=(str(clave)[:80] if clave else None),
                               estado=estado, datos={k: _json(v) for k, v in datos.items()},
                               hallazgos=[dict(regla=h["regla"], detalle=h["detalle"], bloquea=h["bloquea"]) for h in hallazgos]))
        return estado

    def existentes(self, modelo, columna, claves):
        out = {}
        for grupo in _chunks({c for c in claves if c}):
            for fila in self.s.scalars(select(modelo).where(columna.in_(grupo))):
                out[getattr(fila, columna.key)] = fila
        return out

    # ------------------------------------------------------------------------- hojas
    def contenedores(self, filas):
        ex = self.existentes(Contenedor, Contenedor.contenedor_id, [v.get("contenedor_id") for _, v in filas])
        vistos = set()
        for n, v in filas:
            h, cid = [], v.get("contenedor_id")
            f, kf = _ts(v.get("fecha_despacho"))
            if not cid:
                h.append(_h("CARGA", "contenedor_id vacío", True))
            elif cid in vistos:
                h.append(_h("CARGA", f"contenedor_id {cid} repetido en el archivo", True))
            if kf != "ok":
                h.append(_h("T-STD-06", f"fecha_despacho {_motivo_ts(kf)}", True))
            if not v.get("destino"):
                h.append(_h("CARGA", "destino vacío", True))
            existia = False
            if cid in ex and not h:
                e = ex[cid]
                if (e.destino, e.fecha_hora) == (v["destino"], f):
                    existia = True
                else:
                    h.append(_h("CONFLICTO", f"{cid} ya existe con otros datos; no se sobrescribe", True))
            if cid:
                vistos.add(cid)
            if not any(x["bloquea"] for x in h) and not existia:
                self.nuevo["contenedor"].append(dict(contenedor_id=cid, planta=v.get("planta"), booking=v.get("booking"),
                                                     destino=v["destino"], fecha_hora=f, termoregistros=v.get("termoregistros"),
                                                     import_id=self.import_id))
            if not any(x["bloquea"] for x in h):
                self.cont_ok.add(cid)
            self.reg("Contenedores", n, cid, v, h, existia)

    def lotes(self, filas):
        ex = self.existentes(Lote, Lote.lot_id, [v.get("lot_id") for _, v in filas])
        vistos = set()
        for n, v in filas:
            h, lid = [], v.get("lot_id")
            tipo = (v.get("tipo_lote") or "").upper() or None
            f, kf = _ts(v.get("fecha_creacion"))
            if not lid:
                h.append(_h("DQ-01", "lot_id vacío", True))
            elif lid in vistos:
                h.append(_h("DQ-01", f"lot_id {lid} repetido en el archivo", True))
            elif not es_lot_id(lid):
                h.append(_h("T-STD-08", "lot_id no tiene el formato <PREFIJO>-<ULID de 26 caracteres>", False))
            if tipo not in TIPOS_LOTE:
                h.append(_h("CARGA", f"tipo_lote '{v.get('tipo_lote')}' no es COSECHA, PROCESO ni PALLET", True))
            if kf != "ok":
                h.append(_h("T-STD-06", f"fecha_creacion {_motivo_ts(kf)}", True))
            kg = n_jabas = None
            try:
                kg = _num(v.get("kg"))
            except ValueError:
                h.append(_h("CARGA", f"kg '{v.get('kg')}' no es numérico (se guarda vacío)", False))
            try:
                n_jabas = None if v.get("n_jabas") is None else int(_num(v.get("n_jabas")))
            except ValueError:
                h.append(_h("CARGA", f"n_jabas '{v.get('n_jabas')}' no es numérico (se guarda vacío)", False))
            for col in ("fundo", "variedad"):
                if not v.get(col):
                    h.append(_h("CARGA", f"{col} vacío (se guarda 'SIN DATO')", False))
            fuente, fuente_ok = _fuente(v.get("fuente"))
            if v.get("fuente") and not fuente_ok:
                h.append(_h("CARGA", f"fuente '{v['fuente']}' fuera del catálogo SRC-xx / APP-xx", False))
            existia = False
            if lid in ex and not any(x["bloquea"] for x in h):
                e = ex[lid]
                if (e.tipo, e.fecha_creacion, e.codigo_local) == (tipo, f, v.get("codigo_local")):
                    existia = True
                else:
                    h.append(_h("CONFLICTO", f"{lid} ya existe con otros datos; no se sobrescribe", True))
            if lid:
                vistos.add(lid)
            if not any(x["bloquea"] for x in h):
                self.lotes_ok[lid] = (tipo, v.get("fundo"), v.get("variedad"), f, kg, v.get("codigo_local"))
                if not existia:
                    self.nuevo["lote"].append(dict(
                        lot_id=lid, alias_id=None, codigo_local=v.get("codigo_local"), tipo=tipo,
                        fundo=v.get("fundo") or "SIN DATO", planta=v.get("planta"), variedad=v.get("variedad") or "SIN DATO",
                        fecha_creacion=f, kg=kg, n_jabas=n_jabas, fuente=fuente, registrado_por=v.get("registrado_por"),
                        contenedor_id=None, destino=None, descarte_pct=None, etapa_actual="E1", resultado_rechazo=None,
                        merma_real_pct=None, import_id=self.import_id))
            self.reg("Lotes", n, lid, v, h, existia)

    def eventos(self, filas):
        ex = self.existentes(EventoLote, EventoLote.event_id, [v.get("event_id") for _, v in filas])
        faltan = {v.get("lot_id") for _, v in filas if v.get("lot_id") and v["lot_id"] not in self.lotes_ok}
        self._cargar_lotes_existentes(faltan)
        vistos = set()
        for n, v in filas:
            h, eid = [], v.get("event_id")
            etapa = (v.get("etapa") or "").upper() or None
            f, kf = _ts(v.get("ocurrido_en"))
            if not eid:
                h.append(_h("DQ-03", "event_id vacío", True))
            elif eid in vistos:
                h.append(_h("DQ-06", f"event_id {eid} duplicado en el archivo", True))
            if not v.get("lot_id") or v["lot_id"] not in self.lotes_ok:
                h.append(_h("DQ-03", f"el lote {v.get('lot_id')!r} no existe", True))
            if etapa not in ETAPAS:
                h.append(_h("DQ-03", f"etapa '{v.get('etapa')}' no es E1..E7", True))
            if kf != "ok":
                h.append(_h("DQ-03", f"ocurrido_en {_motivo_ts(kf)}: el evento se acepta solo con hora con zona", True))
            if not v.get("rol_responsable"):
                h.append(_h("DQ-03", "falta el rol responsable", True))
            if not v.get("fuente"):
                h.append(_h("DQ-03", "falta la fuente", True))
            fuente, fuente_ok = _fuente(v.get("fuente"))
            if v.get("fuente") and not fuente_ok:
                h.append(_h("DQ-03", f"fuente '{v['fuente']}' fuera del catálogo SRC-xx / APP-xx", False))
            reg, kr = _ts(v.get("registrado_en"))
            if v.get("registrado_en") and kr != "ok":
                h.append(_h("T-STD-06", f"registrado_en {_motivo_ts(kr)} (se guarda vacío)", False))
                reg = None
            elif reg is None:
                reg = None
            elif f and reg < f:
                h.append(_h("DQ-03", "registrado_en es anterior a ocurrido_en", False))
            cont = v.get("contenedor_id")
            if cont and cont not in self.cont_ok:
                h.append(_h("DQ-03", f"contenedor {cont} no está en la hoja Contenedores (se guarda vacío)", False))
                cont = None
            merma, tipo_merma = None, (v.get("tipo_merma") or "").upper() or None
            try:
                merma = _num(v.get("merma_kg"))
            except ValueError:
                h.append(_h("DQ-03", f"merma_kg '{v.get('merma_kg')}' no es numérico (se guarda vacío)", False))
            if merma is not None and tipo_merma not in {"M1", "M2", "M3", "M4"}:
                h.append(_h("SM-06", "merma sin tipo M1..M4", False))
            elif tipo_merma and tipo_merma not in {"M1", "M2", "M3", "M4"}:
                h.append(_h("SM-06", f"tipo_merma '{tipo_merma}' no es M1..M4", False))
            existia = False
            if eid in ex and not any(x["bloquea"] for x in h):
                e = ex[eid]
                if (e.lot_id, e.etapa, e.ocurrido_en) == (v["lot_id"], etapa, f):
                    existia = True
                else:
                    h.append(_h("DQ-06", f"event_id {eid} ya existe con otros datos; no se sobrescribe", True))
            if eid:
                vistos.add(eid)
            if not any(x["bloquea"] for x in h):
                self.eventos_ok[eid] = (v["lot_id"], etapa, f, cont)
                if not existia:
                    self.nuevo["evento"].append(dict(
                        event_id=eid, lot_id=v["lot_id"], etapa=etapa, tipo_evento=v.get("tipo_evento"), ocurrido_en=f,
                        registrado_en=reg, punto=v.get("punto"), contenedor_id=cont, rol_responsable=v.get("rol_responsable"),
                        fuente=fuente, merma_kg=merma, tipo_merma=tipo_merma, detalle=None, import_id=self.import_id))
            self.reg("Eventos", n, eid, v, h, existia)

    def genealogia(self, filas):
        nodos = {x for _, v in filas for x in (v.get("padre_lot_id"), v.get("hijo_lot_id")) if x}
        self._cargar_lotes_existentes(nodos - set(self.lotes_ok))
        for grupo in _chunks(nodos):
            for p, hj in self.s.execute(select(GenealogiaLote.padre, GenealogiaLote.hijo)
                                        .where(GenealogiaLote.padre.in_(grupo) | GenealogiaLote.hijo.in_(grupo))):
                self.adyacencia.setdefault(p, set()).add(hj)
        evs = {v.get("event_id") for _, v in filas if v.get("event_id")} - set(self.eventos_ok)
        self._cargar_eventos_existentes(evs)
        existentes = {(g.padre, g.hijo, g.tipo): g for g in self._gen_existente(nodos)}
        for n, v in filas:
            h, p, hj, tipo = [], v.get("padre_lot_id"), v.get("hijo_lot_id"), (v.get("tipo") or "").upper() or None
            for rol, lid in (("padre", p), ("hijo", hj)):
                if not lid or lid not in self.lotes_ok:
                    h.append(_h("DQ-02", f"el lote {rol} {lid!r} no existe: relación huérfana", True))
            if tipo not in {"SPLIT", "MERGE"}:
                h.append(_h("CARGA", f"tipo '{v.get('tipo')}' no es SPLIT ni MERGE", True))
            if p and p == hj:
                h.append(_h("DQ-02", "un lote no puede ser padre de sí mismo", True))
            elif p and hj and not any(x["bloquea"] for x in h) and self._alcanza(hj, p):
                h.append(_h("DQ-02", "la relación cierra un ciclo en la genealogía", True))
            kg = None
            try:
                kg = _num(v.get("kg_aportado"))
            except ValueError:
                h.append(_h("GR-02", f"kg_aportado '{v.get('kg_aportado')}' no es numérico (se guarda vacío)", False))
            if kg is None and tipo == "MERGE":
                h.append(_h("GR-02", "un MERGE debe indicar los kg aportados por cada padre", False))
            eid = v.get("event_id")
            if eid and eid not in self.eventos_ok:
                h.append(_h("CARGA", f"el evento {eid} no existe o no fue aceptado (se guarda vacío)", False))
                eid = None
            existia = False
            if (p, hj, tipo) in existentes or (p, hj, tipo) in self.gen_ok:
                if (p, hj, tipo) in self.gen_ok:
                    h.append(_h("DQ-02", "relación repetida en el archivo", True))
                else:
                    existia = True
            if not any(x["bloquea"] for x in h):
                self.gen_ok.add((p, hj, tipo))
                self.adyacencia.setdefault(p, set()).add(hj)
                if not existia:
                    self.nuevo["gen"].append(dict(padre=p, hijo=hj, tipo=tipo, event_id=eid, kg_aportado=kg, import_id=self.import_id))
            self.reg("Genealogia", n, f"{p}>{hj}", v, h, existia)

    def calidad(self, filas):
        self._cargar_lotes_existentes({v.get("lot_id") for _, v in filas if v.get("lot_id")} - set(self.lotes_ok))
        ex = self.existentes(ResultadoCalidad, ResultadoCalidad.qa_id, [v.get("qa_id") for _, v in filas])
        ya = {(r.lot_id, r.version): r.qa_id for r in self.s.scalars(
            select(ResultadoCalidad).where(ResultadoCalidad.lot_id.in_({v.get("lot_id") for _, v in filas if v.get("lot_id")}))
        )} if filas else {}
        vistos = set()
        for n, v in filas:
            h, qid, lid = [], v.get("qa_id"), v.get("lot_id")
            estado = (v.get("estado") or "").upper() or None
            ver = None
            try:
                ver = None if v.get("version") is None else int(_num(v["version"]))
            except ValueError:
                pass
            if not qid:
                h.append(_h("DQ-04", "qa_id vacío", True))
            elif qid in vistos:
                h.append(_h("DQ-04", f"qa_id {qid} repetido en el archivo", True))
            if not lid or lid not in self.lotes_ok:
                h.append(_h("DQ-04", f"el lote {lid!r} no existe", True))
            if estado not in ESTADOS_CALIDAD:
                h.append(_h("DQ-04", f"estado '{v.get('estado')}' no es PENDIENTE, HOLD, LIBERADO ni RECHAZADO", True))
            if ver is None:
                h.append(_h("DQ-04", "versión vacía o no numérica", True))
            if (lid, ver) in ya and ya[(lid, ver)] != qid:
                h.append(_h("DQ-04", f"el lote ya tiene la versión {ver} con otro qa_id", True))
            f, kf = _ts(v.get("decidido_en"))
            if kf != "ok":
                h.append(_h("DQ-04", f"decidido_en {_motivo_ts(kf)} (se guarda vacío)", False))
                f = None
            por = v.get("decidido_por")
            rol = (re.match(r"\s*(STK-\d\d)", por).group(1) if por and re.match(r"\s*(STK-\d\d)", por) else None)
            if rol != "STK-04":
                h.append(_h("DQ-04", f"decidido por {por!r}: solo STK-04 Calidad puede decidir el estado; "
                                     "se muestra pero NO cuenta para el estado efectivo", False))
            brix = firmeza = None
            for col, dest in (("brix", "brix"), ("firmeza_g_mm", "firmeza")):
                try:
                    val = _num(v.get(col))
                except ValueError:
                    h.append(_h("DQ-04", f"{col} '{v.get(col)}' no es numérico (se guarda vacío)", False))
                    val = None
                brix, firmeza = (val, firmeza) if dest == "brix" else (brix, val)
            existia = False
            if qid in ex and not any(x["bloquea"] for x in h):
                e = ex[qid]
                if (e.lot_id, e.estado, e.version) == (lid, estado, ver):
                    existia = True
                else:
                    h.append(_h("DQ-04", f"{qid} ya existe con otros datos; no se sobrescribe", True))
            if qid:
                vistos.add(qid)
            if not any(x["bloquea"] for x in h) and not existia:
                ya[(lid, ver)] = qid
                self.nuevo["calidad"].append(dict(qa_id=qid, lot_id=lid, estado=estado, version=ver, decidido_en=f,
                                                  decidido_por=por, decidido_rol=rol, brix=brix, firmeza=firmeza,
                                                  observacion=v.get("observacion"), import_id=self.import_id))
            self.reg("Calidad", n, qid, v, h, existia)

    def lecturas(self, filas):
        ex = self.existentes(LecturaTemperatura, LecturaTemperatura.reading_id, [v.get("reading_id") for _, v in filas])
        vistos = set()
        for n, v in filas:
            h, rid = [], v.get("reading_id")
            f, kf = _ts(v.get("ocurrido_en"))
            if not rid:
                h.append(_h("DQ-05", "reading_id vacío", True))
            elif rid in vistos:
                h.append(_h("DQ-05", f"reading_id {rid} repetido en el archivo", True))
            if not v.get("equipo_id"):
                h.append(_h("DQ-05", "falta el equipo", True))
            if kf in ("vacio", "invalido"):
                h.append(_h("DQ-05", f"ocurrido_en {_motivo_ts(kf)}", True))
            sin_zona = kf == "sin_zona"
            if sin_zona:
                h.append(_h("DQ-05", "hora sin zona horaria: se guardó suponiendo hora de Lima [DE] y queda marcada HORA_SIN_ZONA", False))
            valor = None
            try:
                valor = _num(v.get("valor_c"))
            except ValueError:
                h.append(_h("DQ-05", f"valor_c '{v.get('valor_c')}' no es numérico (se guarda vacío)", False))
            if v.get("valor_c") is None:
                h.append(_h("DQ-05", "lectura sin valor °C", False))
            zona = (v.get("zona") or "").upper() or None
            if zona not in ZONAS:
                h.append(_h("DQ-05", f"zona '{v.get('zona')}' no es TUNEL, CAMARA ni CONTENEDOR", False))
            cont = v.get("contenedor_id")
            if cont and cont not in self.cont_ok:
                h.append(_h("DQ-05", f"contenedor {cont} no está en la hoja Contenedores (se guarda vacío)", False))
                cont = None
            existia = False
            if rid in ex and not any(x["bloquea"] for x in h):
                e = ex[rid]
                if (e.equipo_id, e.valor_c, e.ocurrido_en) == (v["equipo_id"], valor, f):
                    existia = True
                else:
                    h.append(_h("DQ-05", f"{rid} ya existe con otros datos; no se sobrescribe", True))
            if rid:
                vistos.add(rid)
            if not any(x["bloquea"] for x in h) and not existia:
                estado = "SIN_DATO" if valor is None else "FUERA_RANGO" if (valor < -5 or valor > 40) else "OK"
                self.nuevo["lectura"].append(dict(
                    reading_id=rid, lot_id=None, equipo_id=v["equipo_id"], tipo_equipo=v.get("tipo_equipo"),
                    punto=v.get("punto") or (zona or "SIN PUNTO"), zona=zona, contenedor_id=cont, valor_c=valor, ocurrido_en=f,
                    estado=estado, hora_sin_zona=sin_zona, import_id=self.import_id))
            self.reg("Lecturas", n, rid, v, h, existia)

    def excepciones(self, filas):
        self._cargar_lotes_existentes({v.get("lot_id") for _, v in filas if v.get("lot_id")} - set(self.lotes_ok))
        ex = self.existentes(ExcepcionOperativa, ExcepcionOperativa.excepcion_id, [v.get("excepcion_id") for _, v in filas])
        vistos = set()
        for n, v in filas:
            h, xid = [], v.get("excepcion_id")
            f, kf = _ts(v.get("ocurrido_en"))
            if not xid:
                h.append(_h("CARGA", "excepcion_id vacío", True))
            elif xid in vistos:
                h.append(_h("CARGA", f"excepcion_id {xid} repetido en el archivo", True))
            if not v.get("tipo"):
                h.append(_h("CARGA", "falta el tipo de excepción", True))
            if kf != "ok":
                h.append(_h("T-STD-06", f"ocurrido_en {_motivo_ts(kf)}", True))
            lid = v.get("lot_id")
            if lid and lid not in self.lotes_ok:
                h.append(_h("CARGA", f"el lote {lid!r} no existe (la excepción se guarda sin lote)", False))
                lid = None
            existia = False
            if xid in ex and not any(x["bloquea"] for x in h):
                e = ex[xid]
                if (e.tipo, e.lot_id, e.ocurrido_en) == (v["tipo"], lid, f):
                    existia = True
                else:
                    h.append(_h("CARGA", f"{xid} ya existe con otros datos; no se sobrescribe", True))
            if xid:
                vistos.add(xid)
            if not any(x["bloquea"] for x in h) and not existia:
                self.nuevo["excepcion"].append(dict(excepcion_id=xid, tipo=v["tipo"], lot_id=lid, punto=v.get("punto"),
                                                    ocurrido_en=f, registrada_por=v.get("registrada_por"), estado=v.get("estado"),
                                                    detalle=v.get("detalle"), import_id=self.import_id))
            self.reg("Excepciones", n, xid, v, h, existia)

    def codigos(self, filas):
        previos = {(c.codigo_local, c.fuente, c.fecha, c.kg) for c in self.s.scalars(select(CodigoSinVincular))}
        vistos = set()
        for n, v in filas:
            h, cod = [], v.get("codigo_local")
            if not cod:
                h.append(_h("CARGA", "codigo_local vacío", True))
            fuente, ok = _fuente(v.get("fuente"))
            if v.get("fuente") and not ok:
                h.append(_h("CARGA", f"fuente '{v['fuente']}' fuera del catálogo SRC-xx / APP-xx", False))
            fecha = kg = None
            try:
                fecha = _fecha(v.get("fecha"))
            except ValueError:
                h.append(_h("CARGA", f"fecha '{v.get('fecha')}' no es una fecha (se guarda vacía)", False))
            try:
                kg = _num(v.get("kg"))
            except ValueError:
                h.append(_h("CARGA", f"kg '{v.get('kg')}' no es numérico (se guarda vacío)", False))
            llave = (cod, fuente, fecha, kg)
            existia = llave in previos
            if llave in vistos:
                h.append(_h("CARGA", "código repetido en el archivo", True))
            if not any(x["bloquea"] for x in h) and not existia:
                self.nuevo["codigo"].append(dict(codigo_local=cod, fuente=fuente, fundo=v.get("fundo"), variedad=v.get("variedad"),
                                                 fecha=fecha, kg=kg, observacion=v.get("observacion"), estado="PENDIENTE",
                                                 import_id=self.import_id))
            vistos.add(llave)
            self.reg("CodigosSinVincular", n, cod, v, h, existia)

    # ------------------------------------------------------------------------- apoyo
    def _cargar_lotes_existentes(self, ids):
        for grupo in _chunks({i for i in ids if i}):
            for l in self.s.scalars(select(Lote).where(Lote.lot_id.in_(grupo))):
                self.lotes_ok[l.lot_id] = (l.tipo, l.fundo, l.variedad, l.fecha_creacion, l.kg, l.codigo_local)

    def _cargar_eventos_existentes(self, ids):
        for grupo in _chunks({i for i in ids if i}):
            for e in self.s.scalars(select(EventoLote).where(EventoLote.event_id.in_(grupo))):
                self.eventos_ok[e.event_id] = (e.lot_id, e.etapa, e.ocurrido_en, e.contenedor_id)

    def _gen_existente(self, nodos):
        for grupo in _chunks(nodos):
            yield from self.s.scalars(select(GenealogiaLote).where(GenealogiaLote.padre.in_(grupo) | GenealogiaLote.hijo.in_(grupo)))

    def _alcanza(self, desde, hasta) -> bool:
        pila, visto = [desde], set()
        while pila:
            x = pila.pop()
            if x == hasta:
                return True
            if x not in visto:
                visto.add(x)
                pila.extend(self.adyacencia.get(x, ()))
        return False


def _h(regla, detalle, bloquea):
    return dict(regla=regla, detalle=detalle, bloquea=bloquea)


def _motivo_ts(clase):
    return {"vacio": "vacío", "invalido": "no es una fecha ISO 8601", "sin_zona": "sin zona horaria"}[clase]


# ----------------------------------------------------------------------------- etapa actual y contenedor
def recalcular_etapas(s: Session, semillas: set[str]) -> None:
    """etapa_actual = la más avanzada alcanzada por el lote o sus descendientes (igual que en los datos sintéticos).
    Solo toca lotes creados por importaciones (import_id no nulo)."""
    if not semillas:
        return
    comp, frontera = set(semillas), set(semillas)
    hijos: dict[str, set[str]] = {}
    while frontera:
        nuevos = set()
        for grupo in _chunks(frontera):
            for p, h in s.execute(select(GenealogiaLote.padre, GenealogiaLote.hijo)
                                  .where(GenealogiaLote.padre.in_(grupo) | GenealogiaLote.hijo.in_(grupo))):
                hijos.setdefault(p, set()).add(h)
                nuevos |= {p, h} - comp
        comp |= nuevos
        frontera = nuevos
    propia, cont = {}, {}
    for grupo in _chunks(comp):
        for lid, et, c in s.execute(select(EventoLote.lot_id, EventoLote.etapa, EventoLote.contenedor_id)
                                    .where(EventoLote.lot_id.in_(grupo))):
            propia[lid] = max(propia.get(lid, "E1"), et)
            if et == "E7" and c:
                cont[lid] = c
    memo: dict[str, str] = {}

    def etapa(lid, ruta=()):
        if lid in memo:
            return memo[lid]
        if lid in ruta:
            return propia.get(lid, "E1")
        memo[lid] = max([propia.get(lid, "E1")] + [etapa(h, ruta + (lid,)) for h in hijos.get(lid, ())])
        return memo[lid]

    for grupo in _chunks(comp):
        for l in s.scalars(select(Lote).where(Lote.lot_id.in_(grupo), Lote.import_id.is_not(None))):
            nueva = etapa(l.lot_id)
            if nueva != l.etapa_actual or (cont.get(l.lot_id) and l.contenedor_id != cont[l.lot_id]):
                s.execute(update(Lote).where(Lote.lot_id == l.lot_id).values(
                    etapa_actual=nueva, contenedor_id=cont.get(l.lot_id, l.contenedor_id)))


# ----------------------------------------------------------------------------- API del módulo
def importar(s: Session, archivos: list[tuple[str, bytes]], usuario: str) -> dict:
    """Lee, valida y carga. No lanza por filas malas (quedan registradas); solo ErrorImportacion si el archivo no se puede leer."""
    if not archivos:
        raise ErrorImportacion("No se recibió ningún archivo")
    if sum(len(c) for _, c in archivos) > MAX_BYTES:
        raise ErrorImportacion(f"El archivo supera el máximo de {MAX_BYTES // (1024 * 1024)} MB")
    huella = hashlib.sha256()
    for nombre, contenido in sorted(archivos):  # un .xlsx cuenta solo por su contenido; en CSV el nombre identifica la hoja
        huella.update((os.path.basename(nombre).encode() + b"\0" if len(archivos) > 1 else b"") + contenido)
    sha = huella.hexdigest()

    previa = s.scalar(select(Importacion).where(Importacion.sha256 == sha, Importacion.estado == "COMPLETADA"))
    if previa:  # mismo archivo, misma huella: no se vuelve a cargar (idempotencia)
        return dict(previa.resumen, import_id=previa.import_id, repetido=True,
                    mensaje="Este archivo ya fue importado; no se cargó nada de nuevo.")

    hojas, ignoradas, estructura = _leer_hojas(archivos)
    n_filas = sum(len(h["filas"]) for h in hojas.values())
    resumen_vacio = dict(archivo=archivos[0][0], sha256=sha, hojas_ignoradas=ignoradas,
                         hojas_faltantes=[h for h in HOJAS if h not in hojas], estructura=estructura)
    if not n_filas:
        return dict(resumen_vacio, sin_datos=True, import_id=None, repetido=False,
                    hojas={h: dict(objeto=HOJAS[h][0], leidas=0, cargadas=0, marcadas=0, ya_existian=0, no_cargadas=0) for h in hojas},
                    totales=dict(leidas=0, cargadas=0, marcadas=0, ya_existian=0, no_cargadas=0, con_hallazgos=0),
                    hallazgos_por_regla={}, mensaje="Sin datos: el archivo no tiene filas de datos (se leen desde la fila 3).")

    ahora = ahora_utc()
    import_id = ulid(ahora, int.from_bytes(os.urandom(10), "big"))
    c = _Carga(s, import_id)
    metodos = dict(Contenedores=c.contenedores, Lotes=c.lotes, Eventos=c.eventos, Genealogia=c.genealogia, Calidad=c.calidad,
                   Lecturas=c.lecturas, Excepciones=c.excepciones, CodigosSinVincular=c.codigos)
    try:
        for hoja in ORDEN_CARGA:
            if hoja in hojas:
                metodos[hoja](hojas[hoja]["filas"])
        s.add(Importacion(import_id=import_id, archivo=os.path.basename(archivos[0][0])[:200], sha256=sha, importado_por=usuario,
                          importado_en=ahora, estado="COMPLETADA", resumen={}))
        s.flush()
        for tabla, modelo in (("contenedor", Contenedor), ("lote", Lote), ("evento", EventoLote), ("gen", GenealogiaLote),
                              ("calidad", ResultadoCalidad), ("excepcion", ExcepcionOperativa), ("codigo", CodigoSinVincular)):
            for k in range(0, len(c.nuevo[tabla]), 2000):
                s.execute(insert(modelo), c.nuevo[tabla][k:k + 2000])
        for k in range(0, len(c.nuevo["lectura"]), 2000):
            s.execute(insert(LecturaTemperatura), c.nuevo["lectura"][k:k + 2000])
        for k in range(0, len(c.filas), 2000):
            s.execute(insert(ImportFila), c.filas[k:k + 2000])
        s.flush()
        tocados = {x["lot_id"] for x in c.nuevo["lote"]} | {x["lot_id"] for x in c.nuevo["evento"]}
        tocados |= {x["padre"] for x in c.nuevo["gen"]} | {x["hijo"] for x in c.nuevo["gen"]}
        recalcular_etapas(s, tocados)

        por_hoja = {}
        for hoja in HOJAS:
            if hoja not in hojas:
                continue
            est = Counter(f["estado"] for f in c.filas if f["hoja"] == hoja)
            por_hoja[hoja] = dict(objeto=HOJAS[hoja][0], leidas=sum(est.values()), cargadas=est["CARGADA"] + est["MARCADA"],
                                  marcadas=est["MARCADA"], ya_existian=est["YA_EXISTIA"], no_cargadas=est["NO_CARGADA"])
        reglas = Counter(h["regla"] for f in c.filas for h in f["hallazgos"])
        tot = {k: sum(h[k] for h in por_hoja.values()) for k in ("leidas", "cargadas", "marcadas", "ya_existian", "no_cargadas")}
        tot["con_hallazgos"] = sum(1 for f in c.filas if f["hallazgos"])
        resumen = dict(resumen_vacio, sin_datos=False, hojas=por_hoja, totales=tot, hallazgos_por_regla=dict(reglas.most_common()),
                       creados={k: len(v) for k, v in c.nuevo.items()})
        s.execute(update(Importacion).where(Importacion.import_id == import_id).values(resumen=resumen))
        s.commit()
    except Exception:
        s.rollback()
        raise
    return dict(resumen, import_id=import_id, repetido=False,
                mensaje=f"Importación completada: {tot['leidas']} filas leídas, {tot['cargadas']} cargadas, "
                        f"{tot['ya_existian']} ya existían, {tot['no_cargadas']} no cargadas (con hallazgo).")
