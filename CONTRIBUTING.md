# Cómo trabajamos en el equipo

Guía corta para los 3 integrantes. La guía técnica completa está en [docs/GUIA_DEL_PROYECTO.md](docs/GUIA_DEL_PROYECTO.md).

## Roles

| Rol | Qué hace |
|---|---|
| **Responsable del repo** | Prioriza los Issues, revisa los Pull Requests y los une a `main`. Actualiza el mapa de Graphify |
| **Desarrollador** | Toma un Issue asignado, lo resuelve en su propia rama y abre un Pull Request |
| **Tester** | Prueba la demo, reporta errores y mejoras con las plantillas, y confirma cuando algo quedó arreglado |

**Regla de oro: nadie sube directo a `main`.** Todo cambio entra por un Pull Request revisado.

## El ciclo de una tarea

```
Tester reporta  →  Responsable prioriza  →  Dev programa  →  Responsable revisa  →  Tester confirma
   (Issue)            (asigna + etiqueta)     (rama + PR)        (merge)              (cierra o reabre)
```

1. **Reportar:** *Issues → New issue →* "Reportar un error" o "Proponer una mejora". El formulario pide lo necesario.
2. **Asignar:** el responsable pone *Assignee* y la etiqueta (`bug`, `enhancement`, `question`).
3. **Programar** (desde la carpeta del proyecto):
   ```bash
   git checkout main
   git pull
   git checkout -b arreglo-12-descripcion-corta
   # … cambios …
   git add -A
   git commit -m "Qué cambia, en una frase"
   git push -u origin arreglo-12-descripcion-corta
   ```
   En GitHub: botón **Compare & pull request**. Llene la plantilla y escriba `Closes #12`.
4. **Revisar:** el responsable revisa en *Files changed*, comenta o pulsa **Merge pull request**.
5. **Confirmar:** el tester hace `git pull`, prueba y cierra el Issue (o lo reabre explicando qué falta).

Nombres de rama: `arreglo-<n>-…` para errores, `mejora-<n>-…` para mejoras, `modelo-<n>-…` para cambios en el ML.

## Antes de abrir un Pull Request

```bash
docker compose build api
docker compose run --rm api pytest -q api/tests
```

Las 5 pruebas deben pasar. En especial, los **4 casos DEMO** deben seguir dando su resultado (OK verde, ESPERA rojo, FRIO rojo, SENSOR dato no confiable), porque son el guion de la exposición.

Además:
- Si cambió `web/src`: `cd web && npm install && npm run build` y suba también `web/dist`.
- Si cambió `api/models.py`: regenere `db/schema.sql` (ver la guía, sección 12).
- Nunca agregue un botón, endpoint o rol que **libere lotes** (principio PR-06).

---

## Trabajar en el modelo de machine learning

### Dónde está cada cosa

| Qué | Archivo | Qué buscar |
|---|---|---|
| Variables del modelo | `ml/features.py` | `FEATURES` y `variables_pallet()` |
| Modelos que compiten | `ml/modelo.py` | diccionarios `candidatos` (rechazo) y `regs` (merma) en `recalcular()` |
| Separación entrenamiento/prueba | `ml/modelo.py` | `quantile(0.75)` sobre la fecha |
| Umbrales del semáforo | `ml/modelo.py` | `UMBRAL_ROJO`, `UMBRAL_AMARILLO` |
| Métricas de negocio | `ml/modelo.py` | `_metricas_negocio()` |
| Razones en español (SHAP) | `ml/modelo.py` | `frase()` y el bloque de SHAP |
| Datos no confiables | `ml/anomalias.py` | reglas e `IsolationForest` |
| Cómo se generan los datos | `data/sintetico.py` | `_resultado()` (la "verdad" sintética) |

### Medir un cambio sin tocar la base de la demo

Entrena con una base SQLite temporal y muestra las métricas:

```bash
docker compose build api
docker compose run --rm --no-deps -e DATABASE_URL=sqlite:////tmp/exp.db api python -c "from api.bootstrap import preparar; preparar(); from api.db import SessionLocal; from api.models import ModeloVersion; from sqlalchemy import select; import json; m=SessionLocal().scalars(select(ModeloVersion)).first().metricas; print(json.dumps({k: m[k] for k in ('modelo_elegido', 'comparacion', 'merma')}, indent=1, ensure_ascii=False))"
```

**Línea base actual** (semilla fija, 2 000 pallets con resultado; prueba = 25 % más reciente):

| Modelo | AUC | Avisó de cada 10 rechazados | Falsas alarmas / 100 lotes |
|---|---|---|---|
| Regresión logística | 0,875 | 8,1 | 7,4 |
| **Random Forest (elegido)** | **0,881** | 7,7 | 6,6 |

Merma: Random Forest ± 0,100 pp (Ridge ± 0,124 pp).

Anote siempre "antes / después" en el Pull Request (la plantilla tiene la tabla).

### Ideas de mejora (cada una puede ser un Issue)

1. **Calibrar las probabilidades** (`CalibratedClassifierCV`): el semáforo usa la probabilidad como si fuera real; el Random Forest suele exagerarla o quedarse corto.
2. **Elegir los umbrales con datos**, no a mano: por ejemplo, el umbral que avisa de al menos 8 de cada 10 rechazos con la menor cantidad de falsas alarmas.
3. **Validación temporal más robusta**: varios cortes por fecha (`TimeSeriesSplit`) en lugar de uno solo, reportando la media y la variación.
4. **Probar otro modelo**: `HistGradientBoostingClassifier` como tercer candidato.
5. **Métrica para clases desbalanceadas** (solo ~5,7 % se rechaza): agregar *PR-AUC* (`average_precision_score`) junto al AUC.
6. **Nuevas variables**: `descarte_pct` del lote de proceso, fundo o variedad. Ojo: la "verdad" sintética no depende de ellas, así que deberían aportar poco. Es un buen ejercicio para mostrar que el modelo no inventa relaciones.
7. **Medir el detector de anomalías**: guardar en el generador qué anomalía se inyectó a cada pallet y calcular cuántas detecta cada regla y el Isolation Forest.

Recuerde: **todos los datos son sintéticos**. Una mejora en las métricas muestra que la técnica funciona, no que funcionaría igual con datos reales de Beta. Ese es el "siguiente paso: piloto con datos reales".
