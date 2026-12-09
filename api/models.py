"""Tablas del sistema, con los nombres de la arquitectura (DO-01 … DO-08). Todo instante es timestamptz (UTC).

Correspondencia con los campos de la arquitectura donde el nombre de la columna difiere (se conservan por compatibilidad):
- DO-01: `tipo` = tipo_lote · `fecha_creacion`.
- DO-03: `padre`/`hijo` = padre_lot_id/hijo_lot_id.
- DO-05: `equipo` = equipo_id · `valor` = valor_c · `fecha_hora` = ocurrido_en (se renombran en la Fase 6, con AI-M01).
"""
from datetime import datetime

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from api.tipos import UTCDateTime


class Base(DeclarativeBase):
    pass


class Usuario(Base):
    __tablename__ = "usuario"
    usuario: Mapped[str] = mapped_column(String(40), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(80))
    rol: Mapped[str] = mapped_column(String(20))  # gerencia | calidad | planta
    password_hash: Mapped[str] = mapped_column(String(200))


class Contenedor(Base):  # DO-06
    __tablename__ = "contenedor"
    contenedor_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    planta: Mapped[str | None] = mapped_column(String(40), nullable=True)
    booking: Mapped[str | None] = mapped_column(String(30), nullable=True)
    destino: Mapped[str] = mapped_column(String(40))
    fecha_hora: Mapped[datetime] = mapped_column(UTCDateTime)  # fecha_despacho


class Lote(Base):  # DO-01
    __tablename__ = "lote"
    # lot_id: "<PREFIJO_FUNDO>-<ULID26>", único e inmutable (api/ids.py)
    lot_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    # id de la demo anterior (PAL-00001-A, COS-…, DEMO-OK): solo para que los enlaces antiguos sigan funcionando
    alias_id: Mapped[str | None] = mapped_column(String(40), unique=True, index=True, nullable=True)
    codigo_local: Mapped[str | None] = mapped_column(String(40), index=True, nullable=True)  # lo escrito en origen
    tipo: Mapped[str] = mapped_column(String(10), index=True)  # tipo_lote: COSECHA | PROCESO | PALLET
    fundo: Mapped[str] = mapped_column(String(20), index=True)
    planta: Mapped[str | None] = mapped_column(String(40), nullable=True)
    variedad: Mapped[str] = mapped_column(String(30))
    fecha_creacion: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    n_jabas: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fuente: Mapped[str | None] = mapped_column(String(10), nullable=True)  # SRC-xx / APP-xx
    registrado_por: Mapped[str | None] = mapped_column(String(40), nullable=True)
    contenedor_id: Mapped[str | None] = mapped_column(ForeignKey("contenedor.contenedor_id"), nullable=True)
    destino: Mapped[str] = mapped_column(String(40))  # mercado de destino del programa de exportación
    descarte_pct: Mapped[float | None] = mapped_column(Float, nullable=True)  # % descartado en selección (E3), solo PROCESO
    etapa_actual: Mapped[str] = mapped_column(String(3), index=True)  # etapa más avanzada alcanzada (E1..E7)
    # Resultado histórico (sintético) usado solo para entrenar AI-M04: inspección final y merma real.
    # NO es el estado de Calidad (DO-04): ese vive en `resultado_calidad` y solo lo decide STK-04 fuera de la app.
    resultado_rechazo: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    merma_real_pct: Mapped[float | None] = mapped_column(Float, nullable=True)


class EventoLote(Base):  # DO-02
    __tablename__ = "evento_lote"
    event_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    lot_id: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)
    etapa: Mapped[str] = mapped_column(String(3))  # E1..E7
    tipo_evento: Mapped[str | None] = mapped_column(String(30), nullable=True)
    ocurrido_en: Mapped[datetime] = mapped_column(UTCDateTime)
    registrado_en: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    punto: Mapped[str | None] = mapped_column(String(30), nullable=True)
    contenedor_id: Mapped[str | None] = mapped_column(ForeignKey("contenedor.contenedor_id"), nullable=True)
    rol_responsable: Mapped[str | None] = mapped_column(String(40), nullable=True)
    fuente: Mapped[str | None] = mapped_column(String(10), nullable=True)  # SRC-01..07 / APP-xx
    merma_kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    tipo_merma: Mapped[str | None] = mapped_column(String(2), nullable=True)  # M1..M4
    detalle: Mapped[str | None] = mapped_column(String(200), nullable=True)


class GenealogiaLote(Base):  # DO-03
    __tablename__ = "genealogia_lote"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    padre: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)
    hijo: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)
    tipo: Mapped[str] = mapped_column(String(10))  # SPLIT | MERGE
    event_id: Mapped[str | None] = mapped_column(ForeignKey("evento_lote.event_id"), nullable=True)
    kg_aportado: Mapped[float | None] = mapped_column(Float, nullable=True)  # GR-02: kg que aporta el padre al hijo


class Caja(Base):
    __tablename__ = "caja"
    caja_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    pallet_id: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)
    peso_kg: Mapped[float] = mapped_column(Float)


class ResultadoCalidad(Base):  # DO-04 — SOLO LECTURA en la app (PR-06 / GR-04): la decide STK-04 fuera de ella
    __tablename__ = "resultado_calidad"
    __table_args__ = (UniqueConstraint("lot_id", "version", name="uq_calidad_lote_version"),)
    qa_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lot_id: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)
    estado: Mapped[str] = mapped_column(String(12), index=True)  # PENDIENTE | HOLD | LIBERADO | RECHAZADO
    version: Mapped[int] = mapped_column(Integer)
    decidido_en: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    decidido_por: Mapped[str | None] = mapped_column(String(40), nullable=True)
    decidido_rol: Mapped[str | None] = mapped_column(String(20), nullable=True)  # DQ-04: válido solo si es STK-04
    brix: Mapped[float | None] = mapped_column(Float, nullable=True)
    firmeza: Mapped[float | None] = mapped_column(Float, nullable=True)
    observacion: Mapped[str | None] = mapped_column(String(300), nullable=True)


class LecturaTemperatura(Base):  # DO-05
    __tablename__ = "lectura_temperatura"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)  # reading_id
    lot_id: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)  # vínculo lectura ↔ lote
    equipo: Mapped[str] = mapped_column(String(20))  # equipo_id
    tipo_equipo: Mapped[str | None] = mapped_column(String(30), nullable=True)
    punto: Mapped[str] = mapped_column(String(12))  # TUNEL | CAMARA | CONTENEDOR
    zona: Mapped[str | None] = mapped_column(String(12), nullable=True)  # TUNEL | CAMARA | CONTENEDOR
    contenedor_id: Mapped[str | None] = mapped_column(ForeignKey("contenedor.contenedor_id"), nullable=True)
    valor: Mapped[float | None] = mapped_column(Float, nullable=True)  # valor_c
    fecha_hora: Mapped[datetime] = mapped_column(UTCDateTime)  # ocurrido_en
    estado: Mapped[str] = mapped_column(String(12))  # OK | SIN_DATO | FUERA_RANGO


class ReferenciaLocal(Base):  # DO-07 — solo se crea con la aprobación del Data Steward (HITL, AI-M03)
    __tablename__ = "referencia_local"
    __table_args__ = (UniqueConstraint("codigo_local", "fuente", name="uq_referencia_codigo_fuente"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    codigo_local: Mapped[str] = mapped_column(String(40), index=True)
    fuente: Mapped[str] = mapped_column(String(10))
    lot_id: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)
    aprobado_por: Mapped[str] = mapped_column(String(40))
    aprobado_en: Mapped[datetime] = mapped_column(UTCDateTime)


class Alerta(Base):  # DO-08 Excepción
    __tablename__ = "alerta"
    __table_args__ = (UniqueConstraint("lot_id", "tipo", name="uq_alerta_lote_tipo"),)
    alerta_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lot_id: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)
    tipo: Mapped[str] = mapped_column(String(20))  # VALOR_IMPOSIBLE | SIN_LECTURA | SENSOR_PEGADO | ATIPICO | RIESGO_ALTO
    origen: Mapped[str] = mapped_column(String(20))  # REGLA | ISOLATION_FOREST | MODELO
    descripcion: Mapped[str] = mapped_column(String(300))
    fecha_hora: Mapped[datetime] = mapped_column(UTCDateTime)
    estado: Mapped[str] = mapped_column(String(12), default="ABIERTA", index=True)  # ABIERTA | CONFIRMADA | DESCARTADA


class Prediccion(Base):  # AI-M04: riesgo estimado, NO es estado de Calidad
    __tablename__ = "prediccion"
    lot_id: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), primary_key=True)
    prob_rechazo: Mapped[float] = mapped_column(Float, index=True)
    merma_pct: Mapped[float] = mapped_column(Float)
    semaforo: Mapped[str] = mapped_column(String(10), index=True)  # VERDE | AMARILLO | ROJO
    razones: Mapped[list] = mapped_column(JSON)
    variables: Mapped[dict] = mapped_column(JSON)
    modelo: Mapped[str] = mapped_column(String(40))
    fecha_calculo: Mapped[datetime] = mapped_column(UTCDateTime)


class DecisionCalidad(Base):
    __tablename__ = "decision_calidad"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alerta_id: Mapped[int] = mapped_column(ForeignKey("alerta.alerta_id"), index=True)
    usuario: Mapped[str] = mapped_column(ForeignKey("usuario.usuario"))
    decision: Mapped[str] = mapped_column(String(10))  # CONFIRMA | DESCARTA
    comentario: Mapped[str | None] = mapped_column(Text, nullable=True)
    fecha: Mapped[datetime] = mapped_column(UTCDateTime)


class ModeloVersion(Base):
    __tablename__ = "modelo_version"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fecha: Mapped[datetime] = mapped_column(UTCDateTime)
    metricas: Mapped[dict] = mapped_column(JSON)
