# Arquitectura de la demo

> Datos sintéticos. Prototipo académico SI605U · Grupo 03 · Caso Beta.

## Ubicación en la arquitectura

- **Componente de aplicación AC-06 "Motor de riesgo del lote"**: calcula el riesgo de rechazo y la merma por pallet, y detecta datos no confiables.
- **Servicio de aplicación AS-06 (solo consulta)**: la API expone el riesgo, la genealogía y las alertas. No modifica el estado del lote. La única escritura es el registro de la decisión de Calidad sobre una alerta (confirmar o descartar), con usuario y hora.
- **Principio PR-06: solo Calidad libera el lote.** El sistema solo recomienda: no hay endpoint, botón ni rol que libere lotes.

## Objetos de datos usados

| Objeto | Tabla |
|---|---|
| DO-01 Lote | `lote` (COSECHA / PROCESO / PALLET), `caja`, `contenedor` |
| DO-02 EventoLote | `evento_lote` (E1 a E7, `event_id` único) |
| DO-03 Genealogía | `genealogia_lote` (padre, hijo, SPLIT/MERGE) |
| DO-05 LecturaTemperatura | `lectura_temperatura` (vinculada al `lot_id`: resuelve el problema de "temperatura sin lote") |
| DO-08 Excepción | `alerta` + `decision_calidad` |

Resultados del motor: `prediccion` (prob_rechazo, merma_pct, semáforo, razones JSON) y `modelo_version` (métricas).

## Flujo

```
Campo (simulado: data/sintetico.py)
   │  lotes, eventos E1–E7, genealogía, lecturas de temperatura por hora
   ▼
PostgreSQL (db)
   │
   ▼
Python ML (ml/) ─ reglas + Isolation Forest → alerta (dato no confiable)
   │            ─ Regresión logística vs Random Forest (corte por fecha) → prediccion
   │            ─ SHAP → 3 razones en español
   ▼
API FastAPI AS-06 (api/) ─ JWT, roles gerencia / calidad / planta
   ▼
Web React (web/) ─ Panel · Lotes · Detalle · Sobre el modelo
                   Calidad: Confirmar / Descartar alerta (no libera)
```

## Proceso del lote

E1 Cosecha en fundo → E2 Recepción y pesaje → E3 Selección → E4 Calidad → E5 Empaque y paletizado → E6 Prefrío y cámara → E7 Despacho.
Cada lote guarda su `etapa_actual` (la más avanzada alcanzada por él o sus descendientes) y su `destino`; el origen es el fundo. La API expone `GET /etapas`, `GET /etapas/{etapa}/lotes` y `GET /mapa` (solo consulta).
Genealogía simulada: 2 lotes COSECHA → (MERGE) lote PROCESO → (SPLIT) 2 PALLET → 12 cajas → contenedor.
