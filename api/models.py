"""Tablas del sistema, con los nombres de la arquitectura (DO-01 … DO-08). Todo instante es timestamptz (UTC).

Correspondencia con los campos de la arquitectura donde el nombre de la columna difiere (se conservan por compatibilidad):
- DO-01: `tipo` = tipo_lote · `fecha_creacion`.
- DO-03: `padre`/`hijo` = padre_lot_id/hijo_lot_id.
- DO-05: `equipo_id`, `valor_c` y `ocurrido_en` (en la Fase 6 se renombraron las columnas `equipo`, `valor` y `fecha_hora`, con AI-M01).
"""
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, Float, ForeignKey, Integer, String, Text, UniqueConstraint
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


class Importacion(Base):
    """Una carga de la plantilla de captura diaria (Fase 2). Idempotente por huella (sha256) del archivo."""
    __tablename__ = "importacion"
    import_id: Mapped[str] = mapped_column(String(26), primary_key=True)  # ULID
    archivo: Mapped[str] = mapped_column(String(200))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    importado_por: Mapped[str] = mapped_column(String(40))
    importado_en: Mapped[datetime] = mapped_column(UTCDateTime)
    estado: Mapped[str] = mapped_column(String(12))  # COMPLETADA | ERROR
    resumen: Mapped[dict] = mapped_column(JSON)


class ImportFila(Base):
    """TODA fila leída del archivo, con sus hallazgos y los valores originales: nada se borra ni se corrige en silencio (regla 2)."""
    __tablename__ = "import_fila"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    import_id: Mapped[str] = mapped_column(ForeignKey("importacion.import_id"), index=True)
    hoja: Mapped[str] = mapped_column(String(30), index=True)
    fila: Mapped[int] = mapped_column(Integer)  # número de fila en Excel
    clave: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)  # lot_id, event_id, reading_id…
    estado: Mapped[str] = mapped_column(String(12), index=True)  # CARGADA | MARCADA | YA_EXISTIA | NO_CARGADA
    hallazgos: Mapped[list] = mapped_column(JSON)  # [{regla, detalle}]
    datos: Mapped[dict] = mapped_column(JSON)  # valores originales de la fila


class Contenedor(Base):  # DO-06
    __tablename__ = "contenedor"
    contenedor_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    planta: Mapped[str | None] = mapped_column(String(40), nullable=True)
    booking: Mapped[str | None] = mapped_column(String(30), nullable=True)
    destino: Mapped[str] = mapped_column(String(40))
    fecha_hora: Mapped[datetime] = mapped_column(UTCDateTime)  # fecha_despacho
    termoregistros: Mapped[str | None] = mapped_column(String(200), nullable=True)
    import_id: Mapped[str | None] = mapped_column(ForeignKey("importacion.import_id"), index=True, nullable=True)  # Fase 2: qué importación lo creó


class Lote(Base):  # DO-01
    __tablename__ = "lote"
    # lot_id: "<PREFIJO_FUNDO>-<ULID26>", único e inmutable (api/ids.py)
    lot_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    # id de la demo anterior (PAL-00001-A, COS-…, DEMO-OK): solo para que los enlaces antiguos sigan funcionando
    alias_id: Mapped[str | None] = mapped_column(String(40), unique=True, index=True, nullable=True)
    codigo_local: Mapped[str | None] = mapped_column(String(40), index=True, nullable=True)  # lo escrito en origen
    tipo: Mapped[str] = mapped_column(String(10), index=True)  # tipo_lote: COSECHA | PROCESO | PALLET
    fundo: Mapped[str] = mapped_column(String(40), index=True)  # un lote de proceso puede juntar fundos: "FND-OLM-01;FND-OLM-02"
    planta: Mapped[str | None] = mapped_column(String(40), nullable=True)
    variedad: Mapped[str] = mapped_column(String(30))
    fecha_creacion: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    n_jabas: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fuente: Mapped[str | None] = mapped_column(String(10), nullable=True)  # SRC-xx / APP-xx
    registrado_por: Mapped[str | None] = mapped_column(String(40), nullable=True)
    contenedor_id: Mapped[str | None] = mapped_column(ForeignKey("contenedor.contenedor_id"), nullable=True)
    destino: Mapped[str | None] = mapped_column(String(40), nullable=True)  # mercado de destino (lo importado lo trae el contenedor)
    descarte_pct: Mapped[float | None] = mapped_column(Float, nullable=True)  # % descartado en selección (E3), solo PROCESO
    etapa_actual: Mapped[str] = mapped_column(String(3), index=True)  # etapa más avanzada alcanzada (E1..E7)
    # Resultado histórico (sintético) usado solo para entrenar AI-M04: inspección final y merma real.
    # NO es el estado de Calidad (DO-04): ese vive en `resultado_calidad` y solo lo decide STK-04 fuera de la app.
    resultado_rechazo: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    merma_real_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    import_id: Mapped[str | None] = mapped_column(ForeignKey("importacion.import_id"), index=True, nullable=True)  # Fase 2: qué importación lo creó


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
    import_id: Mapped[str | None] = mapped_column(ForeignKey("importacion.import_id"), index=True, nullable=True)  # Fase 2: qué importación lo creó


class GenealogiaLote(Base):  # DO-03
    __tablename__ = "genealogia_lote"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    padre: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)
    hijo: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)
    tipo: Mapped[str] = mapped_column(String(10))  # SPLIT | MERGE
    event_id: Mapped[str | None] = mapped_column(ForeignKey("evento_lote.event_id"), nullable=True)
    kg_aportado: Mapped[float | None] = mapped_column(Float, nullable=True)  # GR-02: kg que aporta el padre al hijo
    import_id: Mapped[str | None] = mapped_column(ForeignKey("importacion.import_id"), index=True, nullable=True)  # Fase 2: qué importación lo creó


class Caja(Base):
    __tablename__ = "caja"
    caja_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    pallet_id: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)
    peso_kg: Mapped[float] = mapped_column(Float)


class ResultadoCalidad(Base):  # DO-04 — SOLO LECTURA en la app (PR-06 / GR-04): la decide STK-04 fuera de ella
    __tablename__ = "resultado_calidad"
    __table_args__ = (UniqueConstraint("lot_id", "version", name="uq_calidad_lote_version"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    qa_id: Mapped[str] = mapped_column(String(30), unique=True)  # id externo del registro de Calidad: "QA-0001"
    lot_id: Mapped[str] = mapped_column(ForeignKey("lote.lot_id"), index=True)
    estado: Mapped[str] = mapped_column(String(12), index=True)  # PENDIENTE | HOLD | LIBERADO | RECHAZADO
    version: Mapped[int] = mapped_column(Integer)
    decidido_en: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    decidido_por: Mapped[str | None] = mapped_column(String(40), nullable=True)
    decidido_rol: Mapped[str | None] = mapped_column(String(20), nullable=True)  # DQ-04: válido solo si es STK-04
    brix: Mapped[float | None] = mapped_column(Float, nullable=True)
    firmeza: Mapped[float | None] = mapped_column(Float, nullable=True)
    observacion: Mapped[str | None] = mapped_column(String(300), nullable=True)
    import_id: Mapped[str | None] = mapped_column(ForeignKey("importacion.import_id"), index=True, nullable=True)  # Fase 2: qué importación lo creó


class LecturaTemperatura(Base):  # DO-05
    __tablename__ = "lectura_temperatura"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reading_id: Mapped[str | None] = mapped_column(String(30), unique=True, nullable=True)  # id externo: "R-000001"
    # Las lecturas importadas (IF-03) no traen lote: los lotes presentes en un punto se deducen por los eventos E6/E7 (Fase 6)
    lot_id: Mapped[str | None] = mapped_column(ForeignKey("lote.lot_id"), index=True, nullable=True)
    equipo_id: Mapped[str] = mapped_column(String(40))
    tipo_equipo: Mapped[str | None] = mapped_column(String(30), nullable=True)
    punto: Mapped[str] = mapped_column(String(40))  # sintético: TUNEL | CAMARA | CONTENEDOR; importado: "CAM-OLM-01"
    zona: Mapped[str | None] = mapped_column(String(12), nullable=True)  # TUNEL | CAMARA | CONTENEDOR
    contenedor_id: Mapped[str | None] = mapped_column(ForeignKey("contenedor.contenedor_id"), nullable=True)
    valor_c: Mapped[float | None] = mapped_column(Float, nullable=True)  # lo que dijo el sensor: ninguna marca de AI-M01 lo modifica
    ocurrido_en: Mapped[datetime] = mapped_column(UTCDateTime)
    estado: Mapped[str] = mapped_column(String(12))  # OK | SIN_DATO | FUERA_RANGO
    # Hora recibida sin zona: se guardó suponiendo hora de Lima [DE] y queda MARCADA (AI-M01: HORA_SIN_ZONA / DQ-05); no se corrige en silencio
    hora_sin_zona: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    import_id: Mapped[str | None] = mapped_column(ForeignKey("importacion.import_id"), index=True, nullable=True)  # Fase 2: qué importación lo creó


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


class ExcepcionOperativa(Base):  # DO-08 registrada en planta (importada); las anomalías de ML se agregan en la Fase 6
    __tablename__ = "excepcion_operativa"
    excepcion_id: Mapped[str] = mapped_column(String(30), primary_key=True)
    tipo: Mapped[str] = mapped_column(String(40))
    lot_id: Mapped[str | None] = mapped_column(ForeignKey("lote.lot_id"), index=True, nullable=True)
    punto: Mapped[str | None] = mapped_column(String(40), nullable=True)
    ocurrido_en: Mapped[datetime] = mapped_column(UTCDateTime)
    registrada_por: Mapped[str | None] = mapped_column(String(40), nullable=True)
    estado: Mapped[str | None] = mapped_column(String(12), nullable=True)
    detalle: Mapped[str | None] = mapped_column(String(300), nullable=True)
    import_id: Mapped[str | None] = mapped_column(ForeignKey("importacion.import_id"), index=True, nullable=True)  # Fase 2: qué importación lo creó
    # Fase 6 · alertas de cadena de frío por punto (sin lot_id): la regla de umbral, AI-M02 (ANOMALIA_SUGERIDA, PREFRIO_LENTO).
    # Ninguna de ellas cambia el estado de Calidad ni pone un lote en HOLD (PR-06).
    origen: Mapped[str | None] = mapped_column(String(12), nullable=True)  # PLANTA (registrada) | REGLA | AI-M02
    zona: Mapped[str | None] = mapped_column(String(12), nullable=True)  # TUNEL | CAMARA | CONTENEDOR
    inicio: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)  # desde cuándo dura el episodio
    fin: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)  # None = sigue abierto al último dato
    valor_max: Mapped[float | None] = mapped_column(Float, nullable=True)  # °C máximo del episodio (mediana de sensores)
    model_version: Mapped[str | None] = mapped_column(String(30), nullable=True)
    ml_anticipo_min: Mapped[float | None] = mapped_column(Float, nullable=True)  # en la regla de umbral: cuántos min antes avisó AI-M02
    lotes_presentes: Mapped[list | None] = mapped_column(JSON, nullable=True)  # pallets en el punto durante el episodio (eventos E6/E7)
    # Fase 7 · cierre de la alerta (la etiqueta): la cierran STK-03 (planta) o STK-04 (calidad); estado pasa de ABIERTA a CONFIRMADA/DESCARTADA
    causa: Mapped[str | None] = mapped_column(String(20), nullable=True)  # COMPRESOR | PUERTA_ABIERTA | SENSOR | CARGA_CALIENTE | OTRO
    cierre_comentario: Mapped[str | None] = mapped_column(String(300), nullable=True)
    cerrada_por: Mapped[str | None] = mapped_column(String(40), nullable=True)
    cerrada_rol: Mapped[str | None] = mapped_column(String(20), nullable=True)  # STK-03 | STK-04
    cerrada_en: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class LecturaScore(Base):  # salida de AI-M02 (AC-07): un puntaje por punto e instante, con la versión del modelo
    __tablename__ = "lectura_score"
    __table_args__ = (UniqueConstraint("punto", "instante", "model_version", name="uq_lectura_score"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    punto: Mapped[str] = mapped_column(String(40), index=True)
    instante: Mapped[datetime] = mapped_column(UTCDateTime)
    valor_c: Mapped[float | None] = mapped_column(Float, nullable=True)  # mediana de los sensores sanos del punto
    base_c: Mapped[float | None] = mapped_column(Float, nullable=True)  # referencia previa del propio punto
    score: Mapped[float | None] = mapped_column(Float, nullable=True)  # desviación robusta (z) sobre esa referencia
    model_version: Mapped[str] = mapped_column(String(30))


class CodigoSinVincular(Base):  # candidatos a DO-07: los resuelve el Data Steward con AI-M03 (Fase 9); aquí solo se registran
    __tablename__ = "codigo_sin_vincular"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    codigo_local: Mapped[str] = mapped_column(String(40), index=True)
    fuente: Mapped[str | None] = mapped_column(String(10), nullable=True)
    fundo: Mapped[str | None] = mapped_column(String(40), nullable=True)
    variedad: Mapped[str | None] = mapped_column(String(40), nullable=True)
    fecha: Mapped[date | None] = mapped_column(Date, nullable=True)
    kg: Mapped[float | None] = mapped_column(Float, nullable=True)
    observacion: Mapped[str | None] = mapped_column(String(300), nullable=True)
    estado: Mapped[str] = mapped_column(String(12), default="PENDIENTE", server_default="PENDIENTE")  # PENDIENTE | APROBADO | RECHAZADO
    # Fase 9: quién lo resolvió y qué sugería AI-M03 en ese momento (lot_id_aprobado solo si se aprobó una candidata)
    resuelto_por: Mapped[str | None] = mapped_column(String(40), nullable=True)
    resuelto_en: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    lot_id_aprobado: Mapped[str | None] = mapped_column(String(40), nullable=True)
    confianza: Mapped[float | None] = mapped_column(Float, nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(30), nullable=True)
    import_id: Mapped[str | None] = mapped_column(ForeignKey("importacion.import_id"), index=True, nullable=True)  # Fase 2: qué importación lo creó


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
