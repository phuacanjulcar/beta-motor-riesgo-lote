"""API de solo consulta AS-06 del Motor de riesgo del lote (AC-06).
El sistema SOLO RECOMIENDA: no existe operación para liberar lotes (PR-06)."""
from datetime import date, datetime, time, timedelta, timezone

import os
import jwt
import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

import time as _t

from api import estado, trazabilidad
from api.bootstrap import verificar_password
from api.db import engine, get_session
from api.seguridad import JWT_SECRET, bearer, requiere, usuario_actual  # noqa: F401
from api.models import (Alerta, Caja, Contenedor, DecisionCalidad, EventoLote, GenealogiaLote, LecturaTemperatura, Lote,
                        ModeloVersion, Prediccion, ReferenciaLocal, ResultadoCalidad, Usuario)
from api.tiempo import LIMA, ahora_utc
from ml.features import marcar_lecturas

TIPOS_DATO = ("VALOR_IMPOSIBLE", "SENSOR_PEGADO", "SIN_LECTURA", "ATIPICO")
ETAPAS = {"E1": "Cosecha en fundo", "E2": "Recepción y pesaje", "E3": "Selección", "E4": "Calidad",
          "E5": "Empaque y paletizado", "E6": "Prefrío y cámara", "E7": "Despacho"}
FUNDOS = {  # ubicación referencial de cada fundo (lat, lon) para el mapa
    "Olmos": dict(region="Lambayeque", lat=-5.98, lon=-79.75),
    "Jayanca": dict(region="Lambayeque", lat=-6.39, lon=-79.82),
    "Pacora": dict(region="Lambayeque", lat=-6.43, lon=-79.84),
    "Ica": dict(region="Ica", lat=-14.07, lon=-75.73),
}
AVISO = "Datos SINTÉTICOS generados para la demo académica; no representan operaciones reales de Beta."

app = FastAPI(title="Motor de riesgo del lote (AC-06) — DEMO", description=AVISO)
# CORS restringido: la web habla con la API por el mismo origen (nginx /api); solo se permiten los orígenes de CORS_ORIGINS.
ORIGENES = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:5173").split(",") if o.strip() and o.strip() != "*"]
app.add_middleware(CORSMiddleware, allow_origins=ORIGENES, allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["Authorization", "Content-Type"])


# ---------------------------------------------------------------- autenticación
class LoginIn(BaseModel):
    usuario: str
    password: str


@app.post("/login")
def login(body: LoginIn, s: Session = Depends(get_session)):
    u = s.get(Usuario, body.usuario.strip().lower())
    if not u or not verificar_password(body.password, u.password_hash):
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    token = jwt.encode({"sub": u.usuario, "rol": u.rol, "nombre": u.nombre,
                        "exp": datetime.now(timezone.utc) + timedelta(hours=8)}, JWT_SECRET, algorithm="HS256")
    return {"token": token, "usuario": u.usuario, "rol": u.rol, "nombre": u.nombre}


# ---------------------------------------------------------------- utilidades
SIN_ESTIMAR = ("Riesgo sin estimar: este pallet viene de una importación y AI-M04 solo se entrena y predice con datos sintéticos. "
               "El estado de Calidad (STK-04) y la trazabilidad sí se muestran.")


def _buscar_lote(s: Session, ident: str) -> Lote | None:
    """Por lot_id (ULID) o por alias_id (el id de la demo anterior: así los enlaces antiguos siguen funcionando)."""
    return s.get(Lote, ident) or s.scalar(select(Lote).where(Lote.alias_id == ident))


def _lotes_no_confiables(s: Session) -> set[str]:
    q = select(Alerta.lot_id).where(Alerta.tipo.in_(TIPOS_DATO), Alerta.estado != "DESCARTADA")
    return set(s.scalars(q))


def _pred_dict(p: Prediccion, no_conf: set[str]) -> dict:
    return dict(prob_rechazo=p.prob_rechazo, merma_pct=p.merma_pct, semaforo=p.semaforo, razones=p.razones,
                variables=p.variables, modelo=p.modelo, fecha_calculo=p.fecha_calculo,
                dato_confiable=p.lot_id not in no_conf)


# ---------------------------------------------------------------- panel
@app.get("/panel")
def panel(s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    df = pd.read_sql(select(Lote.fundo, Prediccion.semaforo, Prediccion.prob_rechazo, Prediccion.merma_pct)
                     .join(Prediccion, Prediccion.lot_id == Lote.lot_id), engine)
    n = len(df)
    por_fundo = []
    for fundo, g in df.groupby("fundo"):
        c = g["semaforo"].value_counts()
        por_fundo.append(dict(fundo=fundo, verde=int(c.get("VERDE", 0)), amarillo=int(c.get("AMARILLO", 0)),
                              rojo=int(c.get("ROJO", 0)), rechazo_estimado_pct=round(100 * g["prob_rechazo"].mean(), 2),
                              merma_pct=round(g["merma_pct"].mean(), 3)))
    c = df["semaforo"].value_counts()
    merma_etapas, merma_fundo = _merma_por_etapa(s)
    abiertas = s.scalar(select(func.count()).select_from(Alerta).where(Alerta.estado == "ABIERTA"))
    abiertas_dato = s.scalar(select(func.count()).select_from(Alerta)
                             .where(Alerta.estado == "ABIERTA", Alerta.tipo.in_(TIPOS_DATO)))
    return dict(
        aviso=AVISO, total_pallets=n,
        n_verde=int(c.get("VERDE", 0)), n_amarillo=int(c.get("AMARILLO", 0)), n_rojo=int(c.get("ROJO", 0)),
        pct_riesgo=round(100 * (c.get("ROJO", 0) + c.get("AMARILLO", 0)) / n, 1) if n else 0,
        pct_rojo=round(100 * c.get("ROJO", 0) / n, 1) if n else 0,
        rechazo_estimado_pct=round(100 * df["prob_rechazo"].mean(), 2) if n else 0,
        merma_estimada_pct=round(df["merma_pct"].mean(), 3) if n else 0,
        meta_rechazo_pct=2.0, linea_base_pct=[3.0, 6.0],
        alertas_abiertas=abiertas, alertas_dato_abiertas=abiertas_dato, por_fundo=por_fundo,
        merma_por_etapa=merma_etapas, merma_por_etapa_fundo=merma_fundo,
    )


PERDIDA_POR_HORA_SIN_FRIO = 0.3  # % por hora antes de enfriar (regla del caso)


def _merma_por_etapa(s: Session):
    """¿Dónde se pierde la fruta? Reparte la pérdida estimada entre etapas:
    E3 selección (descarte medido), E1–E5 espera antes del túnel (0,3 %/h) y E6 cámara (el resto de la merma estimada)."""
    proc = pd.read_sql(select(Lote.fundo, Lote.descarte_pct).where(Lote.tipo == "PROCESO", Lote.descarte_pct.is_not(None)), engine)
    filas = [dict(fundo=f, merma=p.merma_pct, min_a_tunel=(p.variables or {}).get("min_a_tunel", 0.0))
             for f, p in s.execute(select(Lote.fundo, Prediccion).join(Prediccion, Prediccion.lot_id == Lote.lot_id)).all()]
    pal = pd.DataFrame(filas, columns=["fundo", "merma", "min_a_tunel"])
    pal["espera"] = PERDIDA_POR_HORA_SIN_FRIO * pal["min_a_tunel"] / 60
    pal["camara"] = (pal["merma"] - pal["espera"]).clip(lower=0)

    def tramo(pr, pa):
        return [
            dict(clave="seleccion", etapa="E3", nombre="Selección (descarte)", pct=round(float(pr["descarte_pct"].mean()), 2) if len(pr) else 0.0),
            dict(clave="espera", etapa="E1–E5", nombre="Espera antes del túnel", pct=round(float(pa["espera"].mean()), 2) if len(pa) else 0.0),
            dict(clave="camara", etapa="E6", nombre="Prefrío y cámara (pulpa fuera de rango)", pct=round(float(pa["camara"].mean()), 2) if len(pa) else 0.0),
        ]

    por_fundo = []
    for fundo in FUNDOS:
        t = tramo(proc[proc["fundo"] == fundo], pal[pal["fundo"] == fundo])
        por_fundo.append(dict(fundo=fundo, **{x["clave"]: x["pct"] for x in t}))
    return tramo(proc, pal), por_fundo


# ---------------------------------------------------------------- lotes
@app.get("/lotes")
def lotes(fundo: str | None = None, semaforo: str | None = None, etapa: str | None = None, tipo: str | None = None,
          fecha_desde: date | None = None,
          fecha_hasta: date | None = None, q: str | None = None, page: int = Query(1, ge=1),
          size: int = Query(20, ge=1, le=100), s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    # Fase 5: también los lotes importados, que no tienen Prediccion (riesgo «sin estimar»). Sin `tipo`: solo pallets;
    # con tipo=TODOS (o COSECHA/PROCESO) se busca en lotes de cualquier tipo; q busca por lot_id, alias, código local, caja o contenedor.
    base = select(Lote, Prediccion).outerjoin(Prediccion, Prediccion.lot_id == Lote.lot_id)
    # DO-07: el código local de una correspondencia aprobada también encuentra su lote (aunque no sea un pallet)
    por_ref = Lote.lot_id.in_(select(ReferenciaLocal.lot_id).where(ReferenciaLocal.codigo_local.ilike(f"%{q.strip()}%"))) if q else None
    if tipo and tipo.upper() != "TODOS":
        base = base.where(Lote.tipo == tipo.upper())
    elif not tipo:
        base = base.where(or_(Lote.tipo == "PALLET", por_ref) if q else Lote.tipo == "PALLET")
    if fundo:
        base = base.where(Lote.fundo == fundo)
    if semaforo and semaforo.upper() == "SIN_ESTIMAR":
        base = base.where(Prediccion.lot_id.is_(None))
    elif semaforo:
        base = base.where(Prediccion.semaforo == semaforo.upper())
    if etapa:
        base = base.where(Lote.etapa_actual == etapa.upper())
    if fecha_desde:
        base = base.where(Lote.fecha_creacion >= datetime.combine(fecha_desde, time.min, tzinfo=LIMA))
    if fecha_hasta:
        base = base.where(Lote.fecha_creacion < datetime.combine(fecha_hasta + timedelta(days=1), time.min, tzinfo=LIMA))
    if q:
        patron = f"%{q.strip()}%"
        base = base.where(or_(Lote.lot_id.ilike(patron), Lote.alias_id.ilike(patron), Lote.codigo_local.ilike(patron),
                              Lote.contenedor_id.ilike(patron), por_ref,
                              Lote.lot_id.in_(select(Caja.pallet_id).where(Caja.caja_id.ilike(patron))),
                              Lote.lot_id.in_(select(EventoLote.lot_id).where(EventoLote.contenedor_id.ilike(patron)))))
    total = s.scalar(select(func.count()).select_from(base.subquery()))
    filas = s.execute(base.order_by(Prediccion.prob_rechazo.desc().nulls_last(), Lote.fecha_creacion.desc())
                      .offset((page - 1) * size).limit(size)).all()
    no_conf = _lotes_no_confiables(s)
    ids = [l.lot_id for l, _ in filas]
    abiertas = dict(s.execute(select(Alerta.lot_id, func.count()).where(Alerta.lot_id.in_(ids), Alerta.estado == "ABIERTA")
                              .group_by(Alerta.lot_id)).all())
    calidad = estado.estados(s, ids)
    items = [dict(lot_id=l.lot_id, alias_id=l.alias_id, codigo_local=l.codigo_local, fundo=l.fundo, variedad=l.variedad,
                  fecha_hora=l.fecha_creacion, estado_calidad=_resumen_calidad(calidad[l.lot_id]),
                  tipo=l.tipo, etapa_actual=l.etapa_actual, origen=_origen(l.fundo), destino=l.destino,
                  prob_rechazo=p.prob_rechazo if p else None, merma_pct=p.merma_pct if p else None, semaforo=p.semaforo if p else None,
                  riesgo="ESTIMADO" if p else "SIN_ESTIMAR",
                  razon_principal=p.razones[0]["texto"] if p and p.razones else None,
                  alertas_abiertas=abiertas.get(l.lot_id, 0), dato_confiable=l.lot_id not in no_conf) for l, p in filas]
    return dict(total=total, page=page, size=size, items=items)


@app.get("/lotes/{lot_id}")
def lote_detalle(lot_id: str, s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    t0 = _t.perf_counter()
    d = _detalle(lot_id, s)
    d["trazabilidad"]["sm01"] = trazabilidad.sm01(_t.perf_counter() - t0)  # SM-01: tiempo real de la consulta
    return d


def _detalle(lot_id: str, s: Session) -> dict:
    caja = s.get(Caja, lot_id)
    lote = s.get(Lote, caja.pallet_id) if caja else _buscar_lote(s, lot_id)
    if not lote:
        raise HTTPException(404, "Lote no encontrado")
    padres = lambda h: list(s.scalars(select(GenealogiaLote.padre).where(GenealogiaLote.hijo == h)))
    hijos = list(s.scalars(select(GenealogiaLote.hijo).where(GenealogiaLote.padre == lote.lot_id)))

    # Genealogía hacia atrás: cosechas → proceso → pallet
    if lote.tipo == "PALLET":
        proceso_id = next(iter(padres(lote.lot_id)), None)
        cosechas_ids = padres(proceso_id) if proceso_id else []
    elif lote.tipo == "PROCESO":
        proceso_id, cosechas_ids = lote.lot_id, padres(lote.lot_id)
    else:
        proceso_id, cosechas_ids = (hijos[0] if hijos else None), [lote.lot_id]
    proceso = s.get(Lote, proceso_id) if proceso_id else None
    cosechas = [s.get(Lote, c) for c in cosechas_ids]

    ids_eventos = [lote.lot_id] + ([proceso_id] if proceso_id else []) + cosechas_ids
    eventos = s.scalars(select(EventoLote).where(EventoLote.lot_id.in_(ids_eventos)).order_by(EventoLote.ocurrido_en)).all()
    alias = {l.lot_id: l.alias_id for l in [lote, proceso, *cosechas] if l}
    etapas = _etapas(eventos, lote.etapa_actual, alias)

    relacionados = [x for x in [lote, proceso, *cosechas] if x]
    calidad = estado.estados(s, [x.lot_id for x in relacionados])  # Fase 4: estado de Calidad efectivo, solo lectura
    base = dict(consultado=lot_id, es_caja=bool(caja), heredado_de=lote.lot_id if caja else None,
                lote=_lote(lote), etapas=etapas, hijos=hijos, calidad=calidad[lote.lot_id],
                trazabilidad=trazabilidad.completa(s, lote),
                calidad_genealogia={k: _resumen_calidad(v) for k, v in calidad.items()})
    if lote.tipo != "PALLET":
        return dict(base, prediccion=None, lecturas=[], alertas=[],
                    mensaje="La predicción de riesgo se calcula por pallet; este lote aún no llega a empaque o ya se dividió en pallets.",
                    genealogia=dict(cosechas=[_lote(c) for c in cosechas], proceso=_lote(proceso) if proceso else None,
                                    pallet=None, cajas=[], contenedor=None))

    pallet_id = lote.lot_id
    pred = s.get(Prediccion, pallet_id)
    no_conf = _lotes_no_confiables(s)
    cajas = list(s.scalars(select(Caja).where(Caja.pallet_id == pallet_id).order_by(Caja.caja_id)))
    cont = s.get(Contenedor, lote.contenedor_id) if lote.contenedor_id else None

    lec = pd.read_sql(select(LecturaTemperatura.lot_id, LecturaTemperatura.equipo_id.label("equipo"), LecturaTemperatura.punto,
                             LecturaTemperatura.valor_c.label("valor"), LecturaTemperatura.ocurrido_en.label("fecha_hora"), LecturaTemperatura.estado)
                      .where(LecturaTemperatura.lot_id == pallet_id), engine)
    lecturas = []
    if len(lec):
        lec["fecha_hora"] = pd.to_datetime(lec["fecha_hora"])
        lec = marcar_lecturas(lec)
        lecturas = [dict(fecha_hora=r.fecha_hora.isoformat(), valor=None if pd.isna(r.valor) else r.valor,
                         punto=r.punto, equipo=r.equipo, estado=r.estado, anomala=bool(r.anomala))
                    for r in lec.itertuples()]

    alertas = []
    for a in s.scalars(select(Alerta).where(Alerta.lot_id == pallet_id).order_by(Alerta.alerta_id)):
        d = s.scalar(select(DecisionCalidad).where(DecisionCalidad.alerta_id == a.alerta_id))
        alertas.append(_alerta(a, d, lote.alias_id))

    return dict(
        base, prediccion=_pred_dict(pred, no_conf) if pred else None, lecturas=lecturas, alertas=alertas,
        mensaje=None if pred else SIN_ESTIMAR,
        genealogia=dict(
            cosechas=[_lote(c) for c in cosechas], proceso=_lote(proceso) if proceso else None, pallet=_lote(lote),
            # Herencia: cada caja toma el resultado de su pallet
            cajas=[dict(caja_id=c.caja_id, peso_kg=c.peso_kg, semaforo=pred.semaforo if pred else None,
                        prob_rechazo=pred.prob_rechazo if pred else None, heredado_de=pallet_id) for c in cajas],
            contenedor=dict(contenedor_id=cont.contenedor_id, destino=cont.destino, fecha_hora=cont.fecha_hora) if cont else None,
        ),
    )


def _resumen_calidad(c: dict) -> dict:
    return dict(estado=c["estado"], heredado=c["heredado"], hereda_de=c["hereda_de"])


def _etapas(eventos, actual: str, alias: dict | None = None) -> list[dict]:
    """Una fila por etapa E1..E7 (sin duplicados); E1 agrupa los lotes de cosecha que se unieron."""
    filas = []
    for codigo, nombre in ETAPAS.items():
        evs = [e for e in eventos if e.etapa == codigo]
        estado = "actual" if codigo == actual else "hecha" if codigo < actual else "pendiente"
        filas.append(dict(etapa=codigo, nombre=nombre, estado=estado,
                          fecha_hora=evs[0].ocurrido_en if evs else None,
                          eventos=[dict(lot_id=e.lot_id, alias_id=(alias or {}).get(e.lot_id), fecha_hora=e.ocurrido_en,
                                        registrado_en=e.registrado_en, detalle=e.detalle, rol=e.rol_responsable,
                                        fuente=e.fuente, punto=e.punto) for e in evs]))
    return filas


def _origen(fundo: str) -> str:
    return f"Fundo {fundo} ({FUNDOS[fundo]['region']})" if fundo in FUNDOS else fundo


def _lote(l: Lote) -> dict:
    return dict(lot_id=l.lot_id, alias_id=l.alias_id, codigo_local=l.codigo_local, tipo=l.tipo, fundo=l.fundo,
                planta=l.planta, variedad=l.variedad, fecha_hora=l.fecha_creacion, kg=l.kg, n_jabas=l.n_jabas,
                origen=_origen(l.fundo), destino=l.destino, etapa_actual=l.etapa_actual,
                despachado=l.etapa_actual == "E7")


# ---------------------------------------------------------------- mapa de etapas (trazabilidad)
def _unidades():
    """Lotes 'vivos': los que aún no se dividieron ni unieron en otro lote (cosecha sin proceso, proceso sin pallets, pallets)."""
    return select(Lote).where(Lote.lot_id.not_in(select(GenealogiaLote.padre)))


@app.get("/etapas")
def etapas_resumen(fundo: str | None = None, s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    q = select(Lote.etapa_actual, func.count()).where(Lote.lot_id.not_in(select(GenealogiaLote.padre)))
    if fundo:
        q = q.where(Lote.fundo == fundo)
    cuentas = dict(s.execute(q.group_by(Lote.etapa_actual)).all())
    return dict(total=sum(cuentas.values()),
                etapas=[dict(etapa=k, nombre=v, total=cuentas.get(k, 0)) for k, v in ETAPAS.items()])


@app.get("/etapas/{etapa}/lotes")
def etapa_lotes(etapa: str, fundo: str | None = None, page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
                s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    etapa = etapa.upper()
    if etapa not in ETAPAS:
        raise HTTPException(404, "Etapa no existe")
    q = _unidades().where(Lote.etapa_actual == etapa)
    if fundo:
        q = q.where(Lote.fundo == fundo)
    total = s.scalar(select(func.count()).select_from(q.subquery()))
    filas = s.scalars(q.order_by(Lote.fecha_creacion.desc()).offset((page - 1) * size).limit(size)).all()
    preds = {p.lot_id: p for p in s.scalars(select(Prediccion).where(Prediccion.lot_id.in_([l.lot_id for l in filas])))}
    ult = dict(s.execute(select(EventoLote.lot_id, func.max(EventoLote.ocurrido_en))
                         .where(EventoLote.lot_id.in_([l.lot_id for l in filas])).group_by(EventoLote.lot_id)).all())
    items = [dict(_lote(l), ultimo_evento=ult.get(l.lot_id),
                  semaforo=preds[l.lot_id].semaforo if l.lot_id in preds else None,
                  prob_rechazo=preds[l.lot_id].prob_rechazo if l.lot_id in preds else None) for l in filas]
    return dict(etapa=etapa, nombre=ETAPAS[etapa], total=total, page=page, size=size, items=items)


@app.get("/mapa")
def mapa(s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    """Resumen por fundo para el mapa del Perú: pallets, semáforo, etapas y destinos."""
    pal = pd.read_sql(select(Lote.lot_id, Lote.alias_id, Lote.fundo, Lote.destino, Lote.etapa_actual, Prediccion.semaforo,
                             Prediccion.prob_rechazo)
                      .join(Prediccion, Prediccion.lot_id == Lote.lot_id), engine)
    vivos = pd.read_sql(select(Lote.fundo, Lote.etapa_actual).where(Lote.lot_id.not_in(select(GenealogiaLote.padre))), engine)
    salida = []
    for fundo, info in FUNDOS.items():
        g = pal[pal["fundo"] == fundo]
        v = vivos[vivos["fundo"] == fundo]
        en_curso = g[g["etapa_actual"] != "E7"].sort_values("prob_rechazo", ascending=False)
        salida.append(dict(
            fundo=fundo, **info, pallets=len(g), lotes_en_curso=int((v["etapa_actual"] != "E7").sum()),
            semaforo={k: int((g["semaforo"] == k).sum()) for k in ("VERDE", "AMARILLO", "ROJO")},
            etapas={k: int((v["etapa_actual"] == k).sum()) for k in ETAPAS},
            destinos={k: int(n) for k, n in g["destino"].value_counts().items()},
            en_curso=[dict(lot_id=r.lot_id, alias_id=r.alias_id, etapa=r.etapa_actual, semaforo=r.semaforo, prob_rechazo=r.prob_rechazo,
                           destino=r.destino) for r in en_curso.head(8).itertuples()],
        ))
    return dict(aviso=AVISO, fundos=salida)


def _alerta(a: Alerta, d: DecisionCalidad | None, alias_id: str | None = None) -> dict:
    return dict(alerta_id=a.alerta_id, lot_id=a.lot_id, alias_id=alias_id, tipo=a.tipo, origen=a.origen, descripcion=a.descripcion,
                fecha_hora=a.fecha_hora, estado=a.estado,
                decision=dict(usuario=d.usuario, decision=d.decision, comentario=d.comentario, fecha=d.fecha) if d else None)


# ---------------------------------------------------------------- alertas
@app.get("/alertas")
def listar_alertas(estado: str | None = "ABIERTA", tipo: str | None = None, fundo: str | None = None,
                   page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
                   s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    """Bandeja de alertas. estado: ABIERTA | CONFIRMADA | DESCARTADA | TODAS; tipo: DATO | RIESGO_ALTO o un tipo exacto."""
    q = select(Alerta, Lote).join(Lote, Lote.lot_id == Alerta.lot_id)
    if estado and estado.upper() != "TODAS":
        q = q.where(Alerta.estado == estado.upper())
    if tipo:
        q = q.where(Alerta.tipo.in_(TIPOS_DATO) if tipo.upper() == "DATO" else Alerta.tipo == tipo.upper())
    if fundo:
        q = q.where(Lote.fundo == fundo)
    total = s.scalar(select(func.count()).select_from(q.subquery()))
    filas = s.execute(q.order_by(Alerta.fecha_hora.desc(), Alerta.alerta_id.desc()).offset((page - 1) * size).limit(size)).all()
    ids = [a.alerta_id for a, _ in filas]
    decisiones = {d.alerta_id: d for d in s.scalars(select(DecisionCalidad).where(DecisionCalidad.alerta_id.in_(ids)))}
    preds = {p.lot_id: p for p in s.scalars(select(Prediccion).where(Prediccion.lot_id.in_([l.lot_id for _, l in filas])))}
    items = [dict(_alerta(a, decisiones.get(a.alerta_id), l.alias_id), fundo=l.fundo, etapa_actual=l.etapa_actual, destino=l.destino,
                  semaforo=preds[l.lot_id].semaforo if l.lot_id in preds else None) for a, l in filas]
    conteo = dict(s.execute(select(Alerta.estado, func.count()).group_by(Alerta.estado)).all())
    return dict(total=total, page=page, size=size, items=items,
                conteo={k: conteo.get(k, 0) for k in ("ABIERTA", "CONFIRMADA", "DESCARTADA")})


class DecisionIn(BaseModel):
    decision: str  # CONFIRMA | DESCARTA
    comentario: str | None = None


@app.post("/alertas/{alerta_id}/decision")
def decidir(alerta_id: int, body: DecisionIn, s: Session = Depends(get_session), u=Depends(requiere("calidad"))):
    """Calidad solo confirma o descarta la alerta. No libera el lote (PR-06: la liberación es fuera del sistema)."""
    dec = body.decision.upper()
    if dec not in ("CONFIRMA", "DESCARTA"):
        raise HTTPException(422, "decision debe ser CONFIRMA o DESCARTA")
    a = s.get(Alerta, alerta_id)
    if not a:
        raise HTTPException(404, "Alerta no encontrada")
    if a.estado != "ABIERTA":
        raise HTTPException(409, "La alerta ya fue decidida")
    d = DecisionCalidad(alerta_id=a.alerta_id, usuario=u["sub"], decision=dec, comentario=body.comentario, fecha=ahora_utc())
    a.estado = "CONFIRMADA" if dec == "CONFIRMA" else "DESCARTADA"
    s.add(d)
    s.commit()
    return _alerta(a, d)


# ---------------------------------------------------------------- DO-04 y DO-07: SOLO LECTURA (PR-06 / GR-04)
def _calidad(r: ResultadoCalidad) -> dict:
    return dict(qa_id=r.qa_id, lot_id=r.lot_id, estado=r.estado, version=r.version, decidido_en=r.decidido_en,
                decidido_por=r.decidido_por, decidido_rol=r.decidido_rol, brix=r.brix, firmeza=r.firmeza,
                observacion=r.observacion)


@app.get("/calidad")
def calidad_lista(estado: str | None = None, page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
                  s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    """DO-04 ResultadoCalidad. La app solo MUESTRA lo que decidió STK-04; no hay forma de crear ni cambiar un estado."""
    q = select(ResultadoCalidad, Lote.alias_id).join(Lote, Lote.lot_id == ResultadoCalidad.lot_id)
    if estado:
        q = q.where(ResultadoCalidad.estado == estado.upper())
    total = s.scalar(select(func.count()).select_from(q.subquery()))
    filas = s.execute(q.order_by(ResultadoCalidad.decidido_en.desc()).offset((page - 1) * size).limit(size)).all()
    return dict(total=total, page=page, size=size, items=[dict(_calidad(r), alias_id=a) for r, a in filas])


@app.get("/calidad/estados")
def calidad_estados(estado_calidad: str | None = Query(None, alias="estado"), heredado: bool | None = None, page: int = Query(1, ge=1),
                    size: int = Query(20, ge=1, le=100), s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    """Estado de Calidad EFECTIVO de los lotes con alguna decisión de Calidad o con HOLD heredado (los demás son PENDIENTE sin más).
    Solo lectura: muestra lo que decidió STK-04 y lo que se hereda de un ancestro en HOLD (Fase 4)."""
    a = estado.analizar(s)
    candidatos = set(a.decisiones) | set(a.retenido)
    lotes = {l.lot_id: l for l in s.scalars(select(Lote).where(Lote.lot_id.in_(candidatos | set(a.retenido.values()))))} if candidatos else {}
    filas = [dict(lot_id=l, alias_id=lotes[l].alias_id, codigo_local=lotes[l].codigo_local, tipo=lotes[l].tipo, fundo=lotes[l].fundo,
                  etapa_actual=lotes[l].etapa_actual, **estado.estado_de(a, l, lotes)) for l in candidatos if l in lotes]
    conteo = {e: sum(1 for f in filas if f["estado"] == e and not f["heredado"]) for e in estado.ESTADOS}
    conteo["HOLD_HEREDADO"] = sum(1 for f in filas if f["heredado"])
    if estado_calidad:
        filas = [f for f in filas if f["estado"] == estado_calidad.upper()]
    if heredado is not None:
        filas = [f for f in filas if f["heredado"] == heredado]
    orden = {"HOLD": 0, "RECHAZADO": 1, "PENDIENTE": 2, "LIBERADO": 3}
    filas.sort(key=lambda f: (orden[f["estado"]], not f["heredado"], f["codigo_local"] or f["lot_id"]))
    return dict(total=len(filas), page=page, size=size, conteo=conteo, items=filas[(page - 1) * size: page * size])


@app.get("/lotes/{lot_id}/calidad")
def calidad_de_lote(lot_id: str, s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    lote = _buscar_lote(s, lot_id)
    if not lote:
        raise HTTPException(404, "Lote no encontrado")
    hist = s.scalars(select(ResultadoCalidad).where(ResultadoCalidad.lot_id == lote.lot_id)
                     .order_by(ResultadoCalidad.version)).all()
    return dict(lot_id=lote.lot_id, alias_id=lote.alias_id, estado_efectivo=estado.estados(s, [lote.lot_id])[lote.lot_id],
                resultados=[_calidad(r) for r in hist])


@app.get("/referencias-locales")
def referencias_locales(page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
                        s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    """DO-07 ReferenciaLocal: correspondencias código local → lot_id ya aprobadas por el Data Steward."""
    total = s.scalar(select(func.count()).select_from(ReferenciaLocal))
    filas = s.scalars(select(ReferenciaLocal).order_by(ReferenciaLocal.aprobado_en.desc())
                      .offset((page - 1) * size).limit(size)).all()
    return dict(total=total, page=page, size=size,
                items=[dict(codigo_local=r.codigo_local, fuente=r.fuente, lot_id=r.lot_id, aprobado_por=r.aprobado_por,
                            aprobado_en=r.aprobado_en) for r in filas])


# ---------------------------------------------------------------- modelo
@app.get("/modelo/metricas")
def metricas(s: Session = Depends(get_session), _u=Depends(usuario_actual)):
    mv = s.scalars(select(ModeloVersion).order_by(ModeloVersion.id.desc()).limit(1)).first()
    if not mv:
        raise HTTPException(404, "Aún no hay modelo entrenado")
    return dict(mv.metricas, aviso=AVISO)


@app.post("/modelo/recalcular")
def recalcular_modelo(s: Session = Depends(get_session), _u=Depends(requiere("gerencia"))):
    from ml.modelo import recalcular
    return recalcular(s)


@app.get("/salud")
def salud():
    return {"ok": True, "fase": 10}


# Fase 2: importación de la plantilla de captura diaria (GAP-A01, GAP-T08)
from api.rutas_import import router as router_import  # noqa: E402

app.include_router(router_import)

# Fase 3: calidad del dato (DQ-01..DQ-07, GR-07)
from api.rutas_dq import router as router_dq  # noqa: E402

app.include_router(router_dq)

# Fase 5: trazabilidad por contenedor
from api.rutas_traza import router as router_traza  # noqa: E402

app.include_router(router_traza)

# Fase 6: cadena de frío (AI-M01, AI-M02, regla de umbral)
from api.rutas_frio import router as router_frio  # noqa: E402

app.include_router(router_frio)

# Fase 8: brechas (GAP), indicadores SM y KPI de merma
from api.rutas_brechas import router as router_brechas  # noqa: E402
from api.rutas_corresp import router as router_corresp  # noqa: E402

app.include_router(router_brechas)
app.include_router(router_corresp)
