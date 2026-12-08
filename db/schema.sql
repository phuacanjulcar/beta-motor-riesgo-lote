-- Esquema de la base (PostgreSQL). Generado desde api/models.py; se ejecuta al crear el contenedor db.
-- Objetos de datos: DO-01 lote, DO-02 evento_lote, DO-03 genealogia_lote, DO-05 lectura_temperatura, DO-08 alerta.

CREATE TABLE contenedor (
	contenedor_id VARCHAR(30) NOT NULL, 
	destino VARCHAR(40) NOT NULL, 
	fecha_hora TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (contenedor_id)
);


CREATE TABLE modelo_version (
	id SERIAL NOT NULL, 
	fecha TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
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


CREATE TABLE lote (
	lot_id VARCHAR(30) NOT NULL, 
	tipo VARCHAR(10) NOT NULL, 
	fundo VARCHAR(20) NOT NULL, 
	variedad VARCHAR(30) NOT NULL, 
	fecha_hora TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	kg FLOAT, 
	contenedor_id VARCHAR(30), 
	destino VARCHAR(40) NOT NULL, 
	descarte_pct FLOAT, 
	etapa_actual VARCHAR(3) NOT NULL, 
	resultado_rechazo BOOLEAN, 
	merma_real_pct FLOAT, 
	PRIMARY KEY (lot_id), 
	FOREIGN KEY(contenedor_id) REFERENCES contenedor (contenedor_id)
);

CREATE INDEX ix_lote_tipo ON lote (tipo);
CREATE INDEX ix_lote_fecha_hora ON lote (fecha_hora);
CREATE INDEX ix_lote_fundo ON lote (fundo);
CREATE INDEX ix_lote_etapa_actual ON lote (etapa_actual);

CREATE TABLE alerta (
	alerta_id SERIAL NOT NULL, 
	lot_id VARCHAR(30) NOT NULL, 
	tipo VARCHAR(20) NOT NULL, 
	origen VARCHAR(20) NOT NULL, 
	descripcion VARCHAR(300) NOT NULL, 
	fecha_hora TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	estado VARCHAR(12) NOT NULL, 
	PRIMARY KEY (alerta_id), 
	CONSTRAINT uq_alerta_lote_tipo UNIQUE (lot_id, tipo), 
	FOREIGN KEY(lot_id) REFERENCES lote (lot_id)
);

CREATE INDEX ix_alerta_estado ON alerta (estado);
CREATE INDEX ix_alerta_lot_id ON alerta (lot_id);

CREATE TABLE caja (
	caja_id VARCHAR(40) NOT NULL, 
	pallet_id VARCHAR(30) NOT NULL, 
	peso_kg FLOAT NOT NULL, 
	PRIMARY KEY (caja_id), 
	FOREIGN KEY(pallet_id) REFERENCES lote (lot_id)
);

CREATE INDEX ix_caja_pallet_id ON caja (pallet_id);

CREATE TABLE evento_lote (
	event_id VARCHAR(50) NOT NULL, 
	lot_id VARCHAR(30) NOT NULL, 
	etapa VARCHAR(3) NOT NULL, 
	fecha_hora TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	detalle VARCHAR(200), 
	PRIMARY KEY (event_id), 
	FOREIGN KEY(lot_id) REFERENCES lote (lot_id)
);

CREATE INDEX ix_evento_lote_lot_id ON evento_lote (lot_id);

CREATE TABLE genealogia_lote (
	id SERIAL NOT NULL, 
	padre VARCHAR(30) NOT NULL, 
	hijo VARCHAR(30) NOT NULL, 
	tipo VARCHAR(10) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(padre) REFERENCES lote (lot_id), 
	FOREIGN KEY(hijo) REFERENCES lote (lot_id)
);

CREATE INDEX ix_genealogia_lote_hijo ON genealogia_lote (hijo);
CREATE INDEX ix_genealogia_lote_padre ON genealogia_lote (padre);

CREATE TABLE lectura_temperatura (
	id SERIAL NOT NULL, 
	lot_id VARCHAR(30) NOT NULL, 
	equipo VARCHAR(20) NOT NULL, 
	punto VARCHAR(12) NOT NULL, 
	valor FLOAT, 
	fecha_hora TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	estado VARCHAR(12) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(lot_id) REFERENCES lote (lot_id)
);

CREATE INDEX ix_lectura_temperatura_lot_id ON lectura_temperatura (lot_id);

CREATE TABLE prediccion (
	lot_id VARCHAR(30) NOT NULL, 
	prob_rechazo FLOAT NOT NULL, 
	merma_pct FLOAT NOT NULL, 
	semaforo VARCHAR(10) NOT NULL, 
	razones JSON NOT NULL, 
	variables JSON NOT NULL, 
	modelo VARCHAR(40) NOT NULL, 
	fecha_calculo TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (lot_id), 
	FOREIGN KEY(lot_id) REFERENCES lote (lot_id)
);

CREATE INDEX ix_prediccion_prob_rechazo ON prediccion (prob_rechazo);
CREATE INDEX ix_prediccion_semaforo ON prediccion (semaforo);

CREATE TABLE decision_calidad (
	id SERIAL NOT NULL, 
	alerta_id INTEGER NOT NULL, 
	usuario VARCHAR(40) NOT NULL, 
	decision VARCHAR(10) NOT NULL, 
	comentario TEXT, 
	fecha TIMESTAMP WITHOUT TIME ZONE NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(alerta_id) REFERENCES alerta (alerta_id), 
	FOREIGN KEY(usuario) REFERENCES usuario (usuario)
);

CREATE INDEX ix_decision_calidad_alerta_id ON decision_calidad (alerta_id);

