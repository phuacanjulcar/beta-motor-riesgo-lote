## Qué cambia

<!-- Una o dos frases. -->

Closes #<!-- número del Issue -->

## Cómo probarlo

<!-- Pasos para que el revisor o el tester lo comprueben. Ej.: entrar como calidad, abrir DEMO-SENSOR… -->

## Lista de verificación

- [ ] `docker compose run --rm api pytest -q api/tests` pasa (los 4 casos DEMO siguen dando lo esperado)
- [ ] Probé el cambio con `docker compose up --build`
- [ ] Si cambié `web/src`: ejecuté `npm run build` y subí `web/dist`
- [ ] Si cambié `api/models.py`: regeneré `db/schema.sql`
- [ ] Si cambié el modelo (`ml/`): anoto abajo las métricas antes y después
- [ ] El sistema sigue sin ningún botón ni endpoint para "liberar lote" (PR-06)

## Métricas (solo si tocó `ml/`)

| Métrica | Antes | Después |
|---|---|---|
| Modelo elegido | | |
| AUC | | |
| Avisó de cada 10 rechazados | | |
| Falsas alarmas por 100 lotes | | |
| Error medio de merma (pp) | | |
