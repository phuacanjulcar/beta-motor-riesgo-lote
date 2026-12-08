"""Tablas del sistema (nombres tomados de la arquitectura: DO-01, DO-02, DO-03, DO-05, DO-08)."""
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Usuario(Base):
    __tablename__ = "usuario"
    usuario: Mapped[str] = mapped_column(String(40), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(80))
    rol: Mapped[str] = mapped_column(String(20))  # gerencia | calidad | planta
    password_hash: Mapped[str] = mapped_column(String(200))


class Contenedor(Base):
    __tablename__ = "contenedor"
    contenedor_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    destino: Mapped[str] = mapped_column(String(40))
    fecha_hora: Mapped[datetime] = mapped_column(DateTime)


class Lote(Base):  # DO-01
    __tablename__ = "lote"
    lot_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    tipo: Mapped[str] = mapped_column(String(10), index=True)  # COSECHA | PROCESO | PALLET
    fundo: Mapped[str] = mapped_column(String(20), index=True)
    variedad: Mapped[str] = mapped_column(String(30))
    fecha_hora: Mapped[datetime] = mapped_column(DateTime, index=True)
    kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    contenedor_id: Mapped[str | None] = mapped_column(ForeignKey("contenedor.contenedor_id"), nullable=True)
    destino: Mapped[str] = mapped_column(String(40))  # mercado de destino del programa de exportación
    descarte_pct: Mapped[float | None] = mapped_column(Float, nullable=True)  # % descartado en selección (E3), solo PROCESO
    etapa_actual: Mapped[str] = mapped_column(String(3), index=True)  # etapa más avanzada alcanzada (E1..E7)
    # Resultado histórico (sintético) usado solo para entrenar: inspección final y merma real.
    resultado_rechazo: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    merma_real_pct: Mapped[float | None] = mapped_column(Float, nullable=True)


class GenealogiaLote(Base):  # DO-03
    __tablename__ = "genealogia_lote"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    padre: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)
    hijo: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)
    tipo: Mapped[str] = mapped_column(String(10))  # SPLIT | MERGE


class Caja(Base):
    __tablename__ = "caja"
    caja_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    pallet_id: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)
    peso_kg: Mapped[float] = mapped_column(Float)


class EventoLote(Base):  # DO-02
    __tablename__ = "evento_lote"
    event_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    lot_id: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)
    etapa: Mapped[str] = mapped_column(String(3))  # E1..E7
    fecha_hora: Mapped[datetime] = mapped_column(DateTime)
    detalle: Mapped[str | None] = mapped_column(String(200), nullable=True)


class LecturaTemperatura(Base):  # DO-05
    __tablename__ = "lectura_temperatura"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lot_id: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)  # vínculo lectura ↔ lote
    equipo: Mapped[str] = mapped_column(String(20))
    punto: Mapped[str] = mapped_column(String(12))  # TUNEL | CAMARA | CONTENEDOR
    valor: Mapped[float | None] = mapped_column(Float, nullable=True)
    fecha_hora: Mapped[datetime] = mapped_column(DateTime)
    estado: Mapped[str] = mapped_column(String(12))  # OK | SIN_DATO | FUERA_RANGO


class Alerta(Base):  # DO-08 Excepción
    __tablename__ = "alerta"
    __table_args__ = (UniqueConstraint("lot_id", "tipo", name="uq_alerta_lote_tipo"),)
    alerta_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lot_id: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)
    tipo: Mapped[str] = mapped_column(String(20))  # VALOR_IMPOSIBLE | SIN_LECTURA | SENSOR_PEGADO | ATIPICO | RIESGO_ALTO
    origen: Mapped[str] = mapped_column(String(20))  # REGLA | ISOLATION_FOREST | MODELO
    descripcion: Mapped[str] = mapped_column(String(300))
    fecha_hora: Mapped[datetime] = mapped_column(DateTime)
    estado: Mapped[str] = mapped_column(String(12), default="ABIERTA", index=True)  # ABIERTA | CONFIRMADA | DESCARTADA


class Prediccion(Base):
    __tablename__ = "prediccion"
    lot_id: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), primary_key=True)
    prob_rechazo: Mapped[float] = mapped_column(Float, index=True)
    merma_pct: Mapped[float] = mapped_column(Float)
    semaforo: Mapped[str] = mapped_column(String(10), index=True)  # VERDE | AMARILLO | ROJO
    razones: Mapped[list] = mapped_column(JSON)
    variables: Mapped[dict] = mapped_column(JSON)
    modelo: Mapped[str] = mapped_column(String(40))
    fecha_calculo: Mapped[datetime] = mapped_column(DateTime)


class DecisionCalidad(Base):
    __tablename__ = "decision_calidad"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alerta_id: Mapped[int] = mapped_column(ForeignKey("alerta.alerta_id"), index=True)
    usuario: Mapped[str] = mapped_column(ForeignKey("usuario.usuario"))
    decision: Mapped[str] = mapped_column(String(10))  # CONFIRMA | DESCARTA
    comentario: Mapped[str | None] = mapped_column(Text, nullable=True)
    fecha: Mapped[datetime] = mapped_column(DateTime)


class ModeloVersion(Base):
    __tablename__ = "modelo_version"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fecha: Mapped[datetime] = mapped_column(DateTime)
    metricas: Mapped[dict] = mapped_column(JSON)
