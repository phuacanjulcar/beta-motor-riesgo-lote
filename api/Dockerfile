FROM python:3.11-slim
WORKDIR /app
COPY api/requirements.txt api/requirements.txt
# Red lenta: espera hasta 5 min por paquete, reintenta 10 veces y guarda lo descargado
# en una caché que sobrevive a un fallo (el siguiente intento no empieza de cero).
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --default-timeout=300 --retries 10 -r api/requirements.txt
COPY api api
COPY alembic alembic
COPY alembic.ini alembic.ini
COPY data data
COPY ml ml
COPY docs/gap_register.csv docs/gap_register.csv
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
# Al iniciar: crea tablas, siembra usuarios, genera datos sintéticos, entrena y predice (solo si la BD está vacía)
CMD ["sh", "-c", "python -m api.bootstrap && uvicorn api.main:app --host 0.0.0.0 --port 8000"]
