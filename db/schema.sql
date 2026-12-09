-- Esquema de la base (PostgreSQL). Generado desde api/models.py; se ejecuta al crear el contenedor db.
-- Las migraciones (Alembic) viven en alembic/versions; al arrancar, la API marca esta base con la versión actual.
-- Objetos de datos: DO-01 lote, DO-02 evento_lote, DO-03 genealogia_lote, DO-04 resultado_calidad, DO-05 lectura_temperatura,
-- DO-06 contenedor, DO-07 referencia_local, DO-08 alerta + excepcion_operativa; importacion e import_fila (Fase 2).

CREATE TABLE importacion (
	import_id VARCHAR(26) NOT NULL, 
	archivo VARCHAR(200) NOT NULL, 
	sha256 VARCHAR(64) NOT NULL, 
	importado_por VARCHAR(40) NOT NULL, 
	importado_en TIMESTAMP WITH TIME ZONE NOT NULL, 
	estado VARCHAR(12) NOT NULL, 
	resumen JSON NOT NULL, 
	PRIMARY KEY (import_id)
);

CREATE INDEX ix_importacion_sha256 ON importacion (sha256);

CREATE TABLE lectura_score (
	id SERIAL NOT NULL, 
	punto VARCHAR(40) NOT NULL, 
	instante TIMESTAMP WITH TIME ZONE NOT NULL, 
	valor_c FLOAT, 
	base_c FLOAT, 
	score FLOAT, 
	model_version VARCHAR(30) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_lectura_score UNIQUE (punto, instante, model_version)
);

CREATE INDEX ix_lectura_score_punto ON lectura_score (punto);

CREATE TABLE modelo_version (
	id SERIAL NOT NULL, 
	fecha TIMESTAMP WITH TIME ZONE NOT NULL, 
	metricas JSON NOT NULL, 
	PRIMARY KEY (id)
);


CREATE TABLE usuario (
	usuario VARCHAR(40) NOT NULL, 
	nombre VARCHAR(80) NOT NULL, 
	rol VARCHAR(20) NOT NULL, 
	password_hash VARCHAR(200) NOT NULL, 
	PRIMARY KEY (usuario)
);


CREATE TABLE codigo_sin_vincular (
	id SERIAL NOT NULL, 
	codigo_local VARCHAR(40) NOT NULL, 
	fuente VARCHAR(10), 
	fundo VARCHAR(40), 
	variedad VARCHAR(40), 
	fecha DATE, 
	kg FLOAT, 
	observacion VARCHAR(300), 
	estado VARCHAR(12) DEFAULT 'PENDIENTE' NOT NULL, 
	resuelto_por VARCHAR(40), 
	resuelto_en TIMESTAMP WITH TIME ZONE, 
	lot_id_aprobado VARCHAR(40), 
	confianza FLOAT, 
	model_version VARCHAR(30), 
	import_id VARCHAR(26), 
	PRIMARY KEY (id), 
	FOREIGN KEY(import_id) REFERENCES importacion (import_id)
);

CREATE INDEX ix_codigo_sin_vincular_import_id ON codigo_sin_vincular (import_id);
CREATE INDEX ix_codigo_sin_vincular_codigo_local ON codigo_sin_vincular (codigo_local);

CREATE TABLE contenedor (
	contenedor_id VARCHAR(30) NOT NULL, 
	planta VARCHAR(40), 
	booking VARCHAR(30), 
	destino VARCHAR(40) NOT NULL, 
	fecha_hora TIMESTAMP WITH TIME ZONE NOT NULL, 
	termoregistros VARCHAR(200), 
	import_id VARCHAR(26), 
	PRIMARY KEY (contenedor_id), 
	FOREIGN KEY(import_id) REFERENCES importacion (import_id)
);

CREATE INDEX ix_contenedor_import_id ON contenedor (import_id);

CREATE TABLE import_fila (
	id SERIAL NOT NULL, 
	import_id VARCHAR(26) NOT NULL, 
	hoja VARCHAR(30) NOT NULL, 
	fila INTEGER NOT NULL, 
	clave VARCHAR(80), 
	estado VARCHAR(12) NOT NULL, 
	hallazgos JSON NOT NULL, 
	datos JSON NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(import_id) REFERENCES importacion (import_id)
);

CREATE INDEX ix_import_fila_hoja ON import_fila (hoja);
CREATE INDEX ix_import_fila_clave ON import_fila (clave);
CREATE INDEX ix_import_fila_estado ON import_fila (estado);
CREATE INDEX ix_import_fila_import_id ON import_fila (import_id);

CREATE TABLE lote (
	lot_id VARCHAR(40) NOT NULL, 
	alias_id VARCHAR(40), 
	codigo_local VARCHAR(40), 
	tipo VARCHAR(10) NOT NULL, 
	fundo VARCHAR(40) NOT NULL, 
	planta VARCHAR(40), 
	variedad VARCHAR(30) NOT NULL, 
	fecha_creacion TIMESTAMP WITH TIME ZONE NOT NULL, 
	kg FLOAT, 
	n_jabas INTEGER, 
	fuente VARCHAR(10), 
	registrado_por VARCHAR(40), 
	contenedor_id VARCHAR(30), 
	destino VARCHAR(40), 
	descarte_pct FLOAT, 
	etapa_actual VARCHAR(3) NOT NULL, 
	resultado_rechazo BOOLEAN, 
	merma_real_pct FLOAT, 
	import_id VARCHAR(26), 
	PRIMARY KEY (lot_id), 
	FOREIGN KEY(contenedor_id) REFERENCES contenedor (contenedor_id), 
	FOREIGN KEY(import_id) REFERENCES importacion (import_id)
);

CREATE INDEX ix_lote_fecha_creacion ON lote (fecha_creacion);
CREATE INDEX ix_lote_etapa_actual ON lote (etapa_actual);
CREATE INDEX ix_lote_tipo ON lote (tipo);
CREATE INDEX ix_lote_codigo_local ON lote (codigo_local);
CREATE INDEX ix_lote_import_id ON lote (import_id);
CREATE UNIQUE INDEX ix_lote_alias_id ON lote (alias_id);
CREATE INDEX ix_lote_fundo ON lote (fundo);

CREATE TABLE alerta (
	alerta_id SERIAL NOT NULL, 
	lot_id VARCHAR(40) NOT NULL, 
	tipo VARCHAR(20) NOT NULL, 
	origen VARCHAR(20) NOT NULL, 
	descripcion VARCHAR(300) NOT NULL, 
	fecha_hora TIMESTAMP WITH TIME ZONE NOT NULL, 
	estado VARCHAR(12) NOT NULL, 
	PRIMARY KEY (alerta_id), 
	CONSTRAINT uq_alerta_lote_tipo UNIQUE (lot_id, tipo), 
	FOREIGN KEY(lot_id) REFERENCES lote (lot_id)
);

CREATE INDEX ix_alerta_estado ON alerta (estado);
CREATE INDEX ix_alerta_lot_id ON alerta (lot_id);

CREATE TABLE caja (
	caja_id VARCHAR(40) NOT NULL, 
	pallet_id VARCHAR(40) NOT NULL, 
	peso_kg FLOAT NOT NULL, 
	PRIMARY KEY (caja_id), 
	FOREIGN KEY(pallet_id) REFERENCES lote (lot_id)
);

CREATE INDEX ix_caja_pallet_id ON caja (pallet_id);

CREATE TABLE evento_lote (
	event_id VARCHAR(50) NOT NULL, 
	lot_id VARCHAR(40) NOT NULL, 
	etapa VARCHAR(3) NOT NULL, 
	tipo_evento VARCHAR(30), 
	ocurrido_en TIMESTAMP WITH TIME ZONE NOT NULL, 
	registrado_en TIMESTAMP WITH TIME ZONE, 
	punto VARCHAR(30), 
	contenedor_id VARCHAR(30), 
	rol_responsable VARCHAR(40), 
	fuente VARCHAR(10), 
	merma_kg FLOAT, 
	tipo_merma VARCHAR(2), 
	detalle VARCHAR(200), 
	import_id VARCHAR(26), 
	PRIMARY KEY (event_id), 
	FOREIGN KEY(lot_id) REFERENCES lote (lot_id), 
	FOREIGN KEY(contenedor_id) REFERENCES contenedor (contenedor_id), 
	FOREIGN KEY(import_id) REFERENCES importacion (import_id)
);

CREATE INDEX ix_evento_lote_import_id ON evento_lote (import_id);
CREATE INDEX ix_evento_lote_lot_id ON evento_lote (lot_id);

CREATE TABLE excepcion_operativa (
	excepcion_id VARCHAR(30) NOT NULL, 
	tipo VARCHAR(40) NOT NULL, 
	lot_id VARCHAR(40), 
	punto VARCHAR(40), 
	ocurrido_en TIMESTAMP WITH TIME ZONE NOT NULL, 
	registrada_por VARCHAR(40), 
	estado VARCHAR(12), 
	detalle VARCHAR(300), 
	import_id VARCHAR(26), 
	origen VARCHAR(12), 
	zona VARCHAR(12), 
	inicio TIMESTAMP WITH TIME ZONE, 
	fin TIMESTAMP WITH TIME ZONE, 
	valor_max FLOAT, 
	model_version VARCHAR(30), 
	ml_anticipo_min FLOAT, 
	lotes_presentes JSON, 
	causa VARCHAR(20), 
	cierre_comentario VARCHAR(300), 
	cerrada_por VARCHAR(40), 
	cerrada_rol VARCHAR(20), 
	cerrada_en TIMESTAMP WITH TIME ZONE, 
	PRIMARY KEY (excepcion_id), 
	FOREIGN KEY(lot_id) REFERENCES lote (lot_id), 
	FOREIGN KEY(import_id) REFERENCES importacion (import_id)
);

CREATE INDEX ix_excepcion_operativa_import_id ON excepcion_operativa (import_id);
CREATE INDEX ix_excepcion_operativa_lot_id ON excepcion_operativa (lot_id);

CREATE TABLE lectura_temperatura (
	id SERIAL NOT NULL, 
	reading_id VARCHAR(30), 
	lot_id VARCHAR(40), 
	equipo_id VARCHAR(40) NOT NULL, 
	tipo_equipo VARCHAR(30), 
	punto VARCHAR(40) NOT NULL, 
	zona VARCHAR(12), 
	contenedor_id VARCHAR(30), 
	valor_c FLOAT, 
	ocurrido_en TIMESTAMP WITH TIME ZONE NOT NULL, 
	estado VARCHAR(12) NOT NULL, 
	hora_sin_zona BOOLEAN DEFAULT 'false' NOT NULL, 
	import_id VARCHAR(26), 
	PRIMARY KEY (id), 
	UNIQUE (reading_id), 
	FOREIGN KEY(lot_id) REFERENCES lote (lot_id), 
	FOREIGN KEY(contenedor_id) REFERENCES contenedor (contenedor_id), 
	FOREIGN KEY(import_id) REFERENCES importacion (import_id)
);

CREATE INDEX ix_lectura_temperatura_import_id ON lectura_temperatura (import_id);
CREATE INDEX ix_lectura_temperatura_lot_id ON lectura_temperatura (lot_id);

CREATE TABLE prediccion (
	lot_id VARCHAR(40) NOT NULL, 
	prob_rechazo FLOAT NOT NULL, 
	merma_pct FLOAT NOT NULL, 
	semaforo VARCHAR(10) NOT NULL, 
	razones JSON NOT NULL, 
	variables JSON NOT NULL, 
	modelo VARCHAR(40) NOT NULL, 
	fecha_calculo TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (lot_id), 
	FOREIGN KEY(lot_id) REFERENCES lote (lot_id)
);

CREATE INDEX ix_prediccion_prob_rechazo ON prediccion (prob_rechazo);
CREATE INDEX ix_prediccion_semaforo ON prediccion (semaforo);

CREATE TABLE referencia_local (
	id SERIAL NOT NULL, 
	codigo_local VARCHAR(40) NOT NULL, 
	fuente VARCHAR(10) NOT NULL, 
	lot_id VARCHAR(40) NOT NULL, 
	aprobado_por VARCHAR(40) NOT NULL, 
	aprobado_en TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_referencia_codigo_fuente UNIQUE (codigo_local, fuente), 
	FOREIGN KEY(lot_id) REFERENCES lote (lot_id)
);

CREATE INDEX ix_referencia_local_codigo_local ON referencia_local (codigo_local);
CREATE INDEX ix_referencia_local_lot_id ON referencia_local (lot_id);

CREATE TABLE resultado_calidad (
	id SERIAL NOT NULL, 
	qa_id VARCHAR(30) NOT NULL, 
	lot_id VARCHAR(40) NOT NULL, 
	estado VARCHAR(12) NOT NULL, 
	version INTEGER NOT NULL, 
	decidido_en TIMESTAMP WITH TIME ZONE, 
	decidido_por VARCHAR(40), 
	decidido_rol VARCHAR(20), 
	brix FLOAT, 
	firmeza FLOAT, 
	observacion VARCHAR(300), 
	import_id VARCHAR(26), 
	PRIMARY KEY (id), 
	CONSTRAINT uq_calidad_lote_version UNIQUE (lot_id, version), 
	UNIQUE (qa_id), 
	FOREIGN KEY(lot_id) REFERENCES lote (lot_id), 
	FOREIGN KEY(import_id) REFERENCES importacion (import_id)
);

CREATE INDEX ix_resultado_calidad_lot_id ON resultado_calidad (lot_id);
CREATE INDEX ix_resultado_calidad_import_id ON resultado_calidad (import_id);
CREATE INDEX ix_resultado_calidad_estado ON resultado_calidad (estado);

CREATE TABLE decision_calidad (
	id SERIAL NOT NULL, 
	alerta_id INTEGER NOT NULL, 
	usuario VARCHAR(40) NOT NULL, 
	decision VARCHAR(10) NOT NULL, 
	comentario TEXT, 
	fecha TIMESTAMP WITH TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(alerta_id) REFERENCES alerta (alerta_id), 
	FOREIGN KEY(usuario) REFERENCES usuario (usuario)
);

CREATE INDEX ix_decision_calidad_alerta_id ON decision_calidad (alerta_id);

CREATE TABLE genealogia_lote (
	id SERIAL NOT NULL, 
	padre VARCHAR(40) NOT NULL, 
	hijo VARCHAR(40) NOT NULL, 
	tipo VARCHAR(10) NOT NULL, 
	event_id VARCHAR(50), 
	kg_aportado FLOAT, 
	import_id VARCHAR(26), 
	PRIMARY KEY (id), 
	FOREIGN KEY(padre) REFERENCES lote (lot_id), 
	FOREIGN KEY(hijo) REFERENCES lote (lot_id), 
	FOREIGN KEY(event_id) REFERENCES evento_lote (event_id), 
	FOREIGN KEY(import_id) REFERENCES importacion (import_id)
);

CREATE INDEX ix_genealogia_lote_import_id ON genealogia_lote (import_id);
CREATE INDEX ix_genealogia_lote_padre ON genealogia_lote (padre);
CREATE INDEX ix_genealogia_lote_hijo ON genealogia_lote (hijo);

