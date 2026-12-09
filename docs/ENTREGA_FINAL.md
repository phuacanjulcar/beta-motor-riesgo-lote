# Entrega final · Motor de riesgo del lote (AC-06) · SI605U Grupo 03 · Beta (arándano)

Resultado de las Fases 0 a 10 contra la checklist de la interfaz web (A1..G5) y el Gap Register.
**«Antes»** = commit base `58fcb92` (demo original). **«Ahora»** = `HEAD` de la rama `Miguel`.
Los datos son **sintéticos** o del archivo de ejemplo (con fallas puestas a propósito); nada de esto mide la operación real de Beta.

## 1. Veredicto

**Alineada con ajustes.** No hay ningún 🔴 en «No cumple». Quedan 5 ítems en «Parcial» (A6, D4, E2, F4 y G2, ver §2) y 5 brechas de infraestructura más una decisión del Board fuera del alcance.

Resumen de lo que hace hoy la aplicación:
1. **Importa** la captura diaria (Excel/CSV con la plantilla fija o el ejemplo), la guarda por objeto DO-01…DO-08 y **marca** (no borra) las filas con problemas.
2. **Calidad del dato:** DQ-01…DQ-07 y GR-07 con hallazgos por hoja y fila, exportables a CSV.
3. **Trazabilidad:** búsqueda por `lot_id`, código local, caja, contenedor o correspondencia aprobada; genealogía SPLIT/MERGE con kg aportado; línea de tiempo E1→E7; huérfanos; cadena de frío; SM-01/02/03/06.
4. **Estado de Calidad efectivo, solo lectura**, con HOLD heredado.
5. **Machine Learning:** AI-M01 (marcas), AI-M02 (anomalías de frío, método estadístico robusto), regla de umbral aparte, AI-M03 (sugerencias de correspondencia con aprobación del Data Steward) y AI-M04 (riesgo de rechazo, modelo entrenado sobre datos sintéticos).
6. **Brechas y KPI:** las 19 GAP del Gap Register con indicador y estado; merma y rechazo con fórmula única.
7. **Roles de demo:** gerencia, calidad, planta y data steward. Nadie puede liberar un lote ni escribir en OT.

## 2. Checklist A1..G5 (antes / ahora / evidencia)

Leyenda: ✅ Cumple · 🟡 Parcial · ❌ No cumple. Las rutas son relativas a la raíz del repositorio.

### A. Entrada de datos (GAP-A01, D02, T08)
| # | Antes | Ahora | Evidencia | Qué falta |
|---|---|---|---|---|
| A1 | ❌ no había importador | ✅ | `api/importador.py:656` (`importar`), `api/rutas_import.py:26` (`POST /import`), `:20` plantilla; `web/src/pages/Importar.tsx`; `api/tests/test_fase2.py:43` (plantilla vacía) | — |
| A2 | 🟡 DO-01/02/03/05/06 y alertas, sin DO-04 ni DO-07 | ✅ | `api/models.py:64` DO-01, `:91` DO-02, `:109` DO-03, `:127` DO-04, `:144` DO-05, `:53` DO-06, `:163` DO-07, `:174` y `:186` DO-08; hojas en `api/importador.py:31` | La hoja `CodigosSinVincular` es candidata a DO-07, no un DO-07 aún |
| A3 | ❌ ids tipo `PAL-00001-A` | ✅ | `api/ids.py:14-24` (ULID con prefijo de fundo); `api/models.py:67-70` (`lot_id` distinto de `codigo_local`); DQ-01 `api/dq.py:22` | — |
| A4 | ❌ `DateTime` sin zona, una sola fecha por objeto | ✅ | `api/tipos.py:14` (`UTCDateTime` rechaza horas sin zona); `api/models.py:98-99` (`ocurrido_en` y `registrado_en`); migración `0001` | Las lecturas importadas sin zona se cargan marcadas y se supone Lima **[DE]** |
| A5 | 🟡 etapa sí; rol y fuente no | ✅ | `api/models.py:96,102,103` (etapa, rol_responsable, fuente); DQ-03 `api/dq.py:24` | — |
| A6 | ❌ | 🟡 | Estados `CARGADA / MARCADA / YA_EXISTIA / NO_CARGADA` en `api/models.py:40` (`ImportFila`); `web/src/pages/Importar.tsx`; hallazgos en `api/rutas_import.py:60` | Los `event_id` duplicados (DQ-06) y las filas con error bloqueante **no se cargan**: se reportan con su fila y el archivo original queda intacto, pero no entran a la base |

### B. Calidad del dato (GAP-D03)
| # | Antes | Ahora | Evidencia | Qué falta |
|---|---|---|---|---|
| B1 | ❌ | ✅ | `api/dq.py:22-28` (DQ-01…DQ-07); `web/src/pages/CalidadDato.tsx`; `api/tests/test_fase3.py` (23 pruebas) | En el ejemplo solo 1 de 8 reglas cumple, por diseño del archivo |
| B2 | ❌ | ✅ | `api/dq.py:29` (GR-07); pallet de GR-07 en HOLD heredado en `web/src/pages/EstadoCalidad.tsx` | — |
| B3 | ❌ | ✅ | `api/rutas_dq.py:30` (`/dq/hallazgos`: hoja, fila, referencia, detalle); `:40` exportación CSV | — |

### C. Trazabilidad y genealogía (GAP-B01, B02, D01, A02)
| # | Antes | Ahora | Evidencia | Qué falta |
|---|---|---|---|---|
| C1 | 🟡 solo alias de la demo | ✅ | `api/main.py:137-165` (`q` busca `lot_id`, alias, `codigo_local`, caja, contenedor y `ReferenciaLocal`); `web/src/pages/Lotes.tsx:50`; `api/tests/test_fase5.py`, `test_fase10.py` | — |
| C2 | 🟡 pallet→cajas→contenedor, sin vuelta desde el contenedor | ✅ | `api/rutas_traza.py:16,22` (`/contenedores`); `api/trazabilidad.py:126` (contenedores del lote); `web/src/components/Trazabilidad.tsx:72` (cosechas de origen) | — |
| C3 | 🟡 SPLIT/MERGE sin kg | ✅ | `api/models.py:116` (`kg_aportado`); `api/trazabilidad.py:135` (`cosechas_origen`); atribución a fundo en `api/merma.py:36` | Si falta `kg_aportado` se reparte en partes iguales y se declara |
| C4 | ❌ | ✅ | `api/trazabilidad.py:135` (`linea_tiempo`); `web/src/components/Trazabilidad.tsx:125` | — |
| C5 | ❌ | ✅ | `web/src/components/Trazabilidad.tsx:60` (aviso «Huérfano · DQ-02»); `api/indicadores.py:59` (SM-03) | — |
| C6 | ❌ | ✅ | `api/indicadores.py:88` (SM-01, tiempo real medido), `:27` (SM-02); `web/src/pages/Brechas.tsx` | En el ejemplo SM-02 = 83,3 % (< 85 %) por un pallet huérfano |
| C7 | ❌ | ✅ | `api/trazabilidad.py:77` (`cadena_frio_pallet`: túnel→cámara→contenedor); `web/src/components/Trazabilidad.tsx:96` | Las lecturas importadas se asignan al pallet por los eventos E6/E7 **[DE]** |

### D. Autoridad de Calidad y permisos (PR-06, GR-04..06)
| # | Antes | Ahora | Evidencia | Qué falta |
|---|---|---|---|---|
| D1 | ✅ (sin DO-04) | ✅ | `api/models.py:127` (DO-04 de solo lectura); `api/main.py:415-470` (solo `GET`); no existe ninguna ruta que escriba `resultado_calidad` (`api/tests/test_demo.py`, `test_fase4.py`) | — |
| D2 | ❌ | ✅ | `api/estado.py:38` (`analizar`), `:73` (`estado_de`), `:100` (`estados`); `web/src/pages/EstadoCalidad.tsx`; una liberación de otro rol no cuenta (DQ-04) y un descendiente solo sale de HOLD con su propia decisión de STK-04 | — |
| D3 | ✅ | ✅ | Las únicas rutas de escritura: `login`, `POST /alertas/{id}/decision` (`api/main.py:390`, decisión sobre la alerta, no sobre el lote), `/modelo/recalcular`, `/import`, `/frio/recalcular`, `/frio/alertas/{id}/cierre`, `/correspondencias/{id}/aprobar` y `/ninguno`; ninguna toca Calidad ni OT (pruebas `test_fase6.py`, `test_fase7.py`, `test_fase9.py`) | — |
| D4 | 🟡 3 roles | 🟡 | `api/bootstrap.py:68` (usuarios), `api/seguridad.py` (JWT por rol): STK-03 = `planta`, STK-04 = `calidad`, Data Steward, `gerencia` | No hay rol «Owner del modelo»; sin HTTPS ni gestión de usuarios (declarado en README → Limitaciones) |

### E. Machine Learning
| # | Antes | Ahora | Evidencia | Qué falta |
|---|---|---|---|---|
| E1 | 🟡 pegado, imposible, sin dato | ✅ | `ml/features.py:12-30` (pegado, imposible, sin dato), `:30-53` (SALTO_IMPOSIBLE, HORA_SIN_ZONA, SILENCIO); solo agregan columnas, nunca tocan `valor_c` | «Atípico vs vecinos» lo cubre AI-M02 (`ml/m02.py:36`) y, en datos sintéticos, Isolation Forest (`ml/anomalias.py`), no AI-M01 |
| E2 | ❌ | 🟡 | `ml/m02.py:36` (puntaje robusto), `:50` (episodios), `:73` (pre-frío lento); `api/frio.py:165` (explicación en texto); `LecturaScore` en `api/models.py:215` | El puntaje es un **z robusto, no una escala 0–1**, y la explicación es una frase (desviación respecto a la referencia previa), no un ranking de variables |
| E3 | ❌ | ✅ | `api/frio.py:23` (`ZONAS_UMBRAL`: solo cámara y contenedor), `:57` (`regla_umbral`), `:152-156` (anticipo en minutos); chip «ML anticipó 95 min» en `web/src/pages/CadenaFrio.tsx` | — |
| E4 | 🟡 solo AI-M04 | ✅ | `api/rutas_frio.py:107` (cierre Confirmar/Descartar + causa, inmutable), `:130` (precisión), `:155` (exportación CSV/XLSX); `web/src/pages/CadenaFrio.tsx:188-195` | — |
| E5 | ❌ | ✅ | `api/frio.py:94` (`lotes_presentes`); `web/src/pages/CadenaFrio.tsx` («Pallets presentes en el punto»); la alerta no escribe en `resultado_calidad` (`api/tests/test_fase6.py`) | — |
| E6 | ❌ | ✅ | `ml/m03.py:60` (`proponer`, hasta 3, confianza ≥ 0,6); `api/rutas_corresp.py:43,66,86`; `web/src/pages/Correspondencias.tsx`; única creación de `ReferenciaLocal` en `rutas_corresp.py:75` (probado en `test_fase9.py`) | — |
| E7 | ❌ | ✅ | `ml/m02.py:13` (`AI-M02-robusto-v1`), `ml/m03.py:18` (`AI-M03-reglas-v1`); `api/frio.py:28,150`; el alcance (sensores, lecturas) se ve en la pantalla de Cadena de frío | — |
| E8 | ❌ | ✅ | `api/frio.py:167-171` (si AI-M02 falla, la regla sigue y el estado queda `disponible: false`); `api/tests/test_fase6.py` | — |
| E9 | 🟡 | ✅ | AI-M02 «método estadístico robusto, no un modelo entrenado» (`web/src/pages/CadenaFrio.tsx`, `Modelo.tsx:34`); AI-M03 «método de similitud por reglas» (`web/src/pages/Correspondencias.tsx`, `api/rutas_corresp.py:46`); AI-M04 se presenta como riesgo estimado, entrenado con datos sintéticos | — |

### F. Brechas, KPI y evidencia
| # | Antes | Ahora | Evidencia | Qué falta |
|---|---|---|---|---|
| F1 | ❌ | ✅ | «Brechas que atiende: GAP-…» en las 14 pantallas (`web/src/pages/*.tsx`, línea del encabezado, p. ej. `Lotes.tsx:44`, `Panel.tsx:61`, `Alertas.tsx:74`) | — |
| F2 | ❌ | ✅ | `api/brechas.py:50` (`evaluar`), `api/rutas_brechas.py:12`, `web/src/pages/Brechas.tsx`; IDs y decisión desde `docs/gap_register.csv` sin cambios | — |
| F3 | ❌ | ✅ | `api/merma.py:36` (`kpi`); `web/src/pages/MermaRechazo.tsx`; M1–M4 rotulados según A-06; atribución a fundo por `kg_aportado` | Los sintéticos no traen `merma_kg`: el KPI solo se calcula con datos importados |
| F4 | ❌ | 🟡 | DQ en CSV (`api/rutas_dq.py:40`); alertas y etiquetas en CSV/XLSX (`api/rutas_frio.py:155`) | Faltan exportaciones de correspondencias aprobadas (solo `GET /referencias-locales`), KPI y brechas |
| F5 | ❌ | ✅ | `web/src/pages/Brechas.tsx` (pie): «Atendida no significa cerrada: una brecha solo la cierra el Board con datos reales» | — |

### G. Calidad técnica
| # | Antes | Ahora | Evidencia | Qué falta |
|---|---|---|---|---|
| G1 | ❌ | ✅ | `api/tests/test_fase2.py:43` (plantilla vacía), pruebas con el ejemplo en fases 2 a 10; recorrido en navegador con el ejemplo | — |
| G2 | ❌ clave por defecto en código y CORS `*` | 🟡 | `api/seguridad.py` (`JWT_SECRET` obligatorio, rechaza la clave de ejemplo); `docker-compose.yml:22`; CORS restringido en `api/main.py` (`ORIGENES`); `.env` fuera del repositorio | Las contraseñas de demo (`demo123`, `api/bootstrap.py:68`) y la clave `beta` de PostgreSQL están en el código y el README; son de demo local |
| G3 | 🟡 | ✅ | `web/src/components/AvisoSintetico.tsx`; «estimado [DE]» en `DondeSePierde.tsx` y `MermaRechazo.tsx`; `[DE]` en `ml/features.py:30` | — |
| G4 | 🟡 | ✅ | Textos en español; nombres STK, APP, SRC, DO, DQ, GR, GAP, AI-M del repositorio | — |
| G5 | ✅ | ✅ | `README.md` (`.env`, `docker compose up --build`, puerto 5433, usuarios, guion, pruebas, limitaciones) | — |

**Conteo ahora:** 34 ✅ · 5 🟡 (A6, D4, E2, F4, G2) · 0 ❌ — de 39 ítems. **Antes:** 3 ✅ · 11 🟡 · 25 ❌ (D1, D3 y G5 ya cumplían; el resto lo evalué con `git grep` sobre `58fcb92`).

## 3. Contradicciones con la arquitectura

No encontré ninguna en el código actual. Controles y su evidencia:
- **Cambiar el estado de Calidad:** no existe ruta que escriba `resultado_calidad`; las alertas de frío, AI-M02, AI-M03 y los KPI no la tocan (pruebas que cuentan las filas antes y después: `test_fase6.py`, `test_fase7.py`, `test_fase9.py`). El estado HOLD heredado es un cálculo de lectura.
- **Borrar o corregir datos de origen:** el importador carga y **marca**; los valores medidos no se modifican (AI-M01 solo agrega columnas). Salvedad: los `event_id` duplicados y las filas con error bloqueante no se cargan (se reportan).
- **Alta de correspondencias sin aprobación:** `ReferenciaLocal(` se instancia una sola vez, en `api/rutas_corresp.py:75`, solo para `data_steward` y solo para una candidata propuesta por AI-M03.
- **Presentar una regla como IA entrenada:** AI-M02 y AI-M03 se rotulan como método estadístico / de similitud por reglas. AI-M04 sí es un modelo entrenado, sobre datos sintéticos.
- **Escritura en OT:** ninguna ruta ni pantalla.

## 4. Pantalla → DO / DQ-GR / AI-M / GAP

| Pantalla (ruta) | DO | DQ / GR | AI-M | GAP |
|---|---|---|---|---|
| Panel (`/panel`) | DO-01, DO-05 | — | AI-M04 | B05 |
| Importar (`/importar`) | DO-01…DO-08 | DQ-03, DQ-06 (al cargar) | — | A01, T08 |
| Correspondencias (`/correspondencias`) | DO-07 | — | AI-M03 | B01, D01, D03 |
| Cadena de frío (`/cadena-de-frio`) | DO-05, DO-08 | DQ-05 | AI-M01, AI-M02 (+ regla de umbral) | B02, B04, T01, T04, T06 |
| Estado de Calidad (`/estado-calidad`) | DO-04, DO-03 | DQ-04, DQ-07, GR-05, GR-06, GR-07 | — | D02, D03 |
| Calidad del dato (`/calidad-del-dato`) | todos | DQ-01…DQ-07, GR-07 | — | D02, D03 |
| Brechas (`/brechas`) | todos | todas | — | las 19 |
| Merma y rechazo (`/merma-rechazo`) | DO-02, DO-03, DO-04 | — | — | B05, B02 |
| Lotes (`/lotes`) | DO-01, DO-07 | DQ-01 | AI-M04 | B01, B02, D01, A02 |
| Detalle (`/lotes/:id`) | DO-01, 02, 03, 04, 05, 06 | DQ-02, GR-01…GR-03 | AI-M04 | B02, D01, A02 |
| Alertas (`/alertas`) | DO-08 | GR-07 | AI-M04 | B04 |
| Etapas (`/etapas`) | DO-02 | — | — | B02 |
| Mapa (`/mapa`) | DO-01, DO-06 | — | AI-M04 | B02 |
| Sobre el modelo (`/modelo`) | — | — | AI-M02, AI-M04 | B05, T06 |

## 5. Brechas (Gap Register, 19)

Con el ejemplo importado (base viva): **5 atendidas · 8 con hallazgos · 6 fuera del alcance · 0 sin datos.**
- **Atendidas:** B01, B05, A02, T06, T08.
- **Con hallazgos** (los datos del ejemplo incumplen el indicador, por diseño): B02 (SM-02 83,3 %), B04 (GR-07 = 1), D01 (SM-03 8,3 %), D02 (3 eventos rechazados), D03 (1 de 8 reglas), A01 (99,93 %), T01 (99,33 %), T04 (99,32 %).
- **Fuera del alcance:** A03, T02, T03, T05, T07 (infraestructura) y B03 (decisión del Board). Es razonable en un prototipo.
- Ninguna se declara «cerrada»: la cierra el Board con datos reales.

## 6. Migraciones, endpoints, pantallas

**Migraciones (Alembic):** `0001` esquema DO-01…DO-08 + ULID y zonas · `0002` importación · `0003` cadena de frío (`equipo_id/valor_c/ocurrido_en`, scores) · `0004` cierre de alertas · `0005` auditoría de correspondencias. Probadas up/down/up/check sobre una copia de la base.

**Endpoints nuevos** (todos de lectura salvo los marcados ✎):
`/import` ✎, `/import/plantilla`, `/import/{id}`, `/import/{id}/hallazgos`, `/dq`, `/dq/hallazgos`, `/dq/export.csv`, `/lotes` (búsqueda ampliada), `/lotes/{id}` (trazabilidad), `/contenedores`, `/contenedores/{id}`, `/calidad`, `/calidad/estados`, `/lotes/{id}/calidad`, `/referencias-locales`, `/frio/puntos`, `/frio/serie`, `/frio/alertas`, `/frio/recalcular` ✎ (derivado), `/frio/alertas/{id}/cierre` ✎ (etiqueta), `/frio/precision`, `/frio/export`, `/brechas`, `/indicadores`, `/kpi/merma`, `/correspondencias`, `/correspondencias/{id}/aprobar` ✎ (DO-07, solo Data Steward), `/correspondencias/{id}/ninguno` ✎.

**Pantallas nuevas:** Importar, Calidad del dato, Estado de Calidad, Cadena de frío, Brechas, Merma y rechazo, Correspondencias. Las 7 originales (Panel, Lotes, Detalle, Alertas, Etapas, Mapa, Sobre el modelo) se conservan.

## 7. Resultados de las pruebas

`pytest -q api/tests` → **136 pasan, 0 fallan** (con los archivos del repositorio montados; sin montarlos se omiten 2 pruebas de la Fase 10 que leen README, compose y `.env.example`). Por archivo: demo 5 · fase0 1 · fase1 10 · fase2 12 · fase3 23 · fase4 13 · fase5 11 · fase6 13 · fase7 7 · fase8 11 · fase9 15 · fase10 15.

Los 4 casos DEMO siguen igual: DEMO-OK VERDE, DEMO-ESPERA ROJO, DEMO-FRIO ROJO, DEMO-SENSOR «dato no confiable» (`test_demo.py` y recorrido en navegador).

**Recorrido en navegador** (Chromium headless contra `localhost:3000`, guion completo de 21 pasos con los 4 roles): 21/21 correctos, sin errores de consola ni de red. Capturas en `docs/capturas/` (índice en `docs/capturas/README.md`).

## 8. Riesgos y limitaciones (honestos)

1. **Datos:** todo es sintético o un archivo de ejemplo con fallas puestas a propósito; las métricas muestran que el flujo funciona, no la precisión real.
2. **AI-M02 y AI-M03 no son modelos entrenados.** Sus umbrales (z ≥ 3 en 3 lecturas, confianza ≥ 0,6, pesos) los fijó el equipo y deben validarse con Calidad y el Data Steward. AI-M03 depende de que el código tenga la forma prefijo + fundo + día-mes + secuencia.
3. **AI-M02:** el puntaje no está en escala 0–1 y la explicación es textual (E2 parcial).
4. **Supuestos [DE]:** 0,3 %/h de pérdida por espera, 3 °C de salto máximo, Lima para horas sin zona, asignación de lecturas a pallets por eventos E6/E7.
5. **Filas no cargadas:** los `event_id` duplicados y las filas bloqueantes se reportan pero no entran a la base.
6. **Seguridad de demo:** usuarios sembrados con contraseña `demo123`, PostgreSQL con clave `beta`, sin HTTPS ni cierre de sesión en el servidor. No publicar sin cambiarlos.
7. **`web/dist` se compila fuera de Docker.** En las Fases 8 y 9 quedó desactualizado y solo se detectó en la Fase 10; hoy está recompilado y verificado en el navegador. Quien edite `web/src` debe recompilarlo.
8. **Incidente en la base de demo:** durante la verificación borré por error las 40 referencias locales sintéticas; las regeneré con el generador determinista (mismos `lot_id`, verificado) y la base quedó limpia (40 referencias, 7 códigos pendientes, 3 alertas de frío abiertas).
9. **Sin Node en el equipo del autor:** la web se compiló dentro de un contenedor `node:20-alpine`.
10. **Rótulo del KPI:** el ejemplo trae 10 kg de M2 en E5 (A-06 dice que M2 es E3); se muestra como hallazgo, sin corregir.

## 9. Guion de demo (5 minutos)

Preparación: `cp .env.example .env` (poner `JWT_SECRET` propio) y `docker compose up --build`; abrir `http://localhost:3000`. Usuarios y contraseñas en el README.

| Min | Paso | Qué decir |
|---|---|---|
| 0:00 | Login `gerencia` → **Panel** | Datos sintéticos (aviso amarillo); «el sistema recomienda, Calidad decide»; merma «estimado [DE]» |
| 0:45 | **Lotes** → DEMO-OK, DEMO-ESPERA, DEMO-FRIO, DEMO-SENSOR | VERDE, ROJO (espera 120 min), ROJO (pulpa 2,0 °C), «dato no confiable» |
| 1:30 | Entrar como `datasteward` → **Importar** el ejemplo | Se cargan y **marcan** las filas; nada se borra |
| 2:00 | **Calidad del dato** y **Estado de Calidad** | DQ-01…07 y GR-07; el pallet de GR-07 en HOLD heredado |
| 2:30 | **Lotes** → buscar `PAL-OLM-1014-006` | Trazabilidad, huérfano, línea de tiempo, SM-01 con tiempo real |
| 3:00 | **Correspondencias** | AI-M03 sugiere (método de similitud, no entrenado); **Aprobar #1**; buscar el código en Lotes |
| 3:45 | **Cadena de frío** → CAM-OLM-01; entrar como `planta` y cerrar la alerta | AI-M02 avisa 02:50 y la regla 04:25 («ML anticipó 95 min»); la regla no aplica al túnel; el cierre no cambia la Calidad |
| 4:30 | **Brechas** y **Merma y rechazo** | 19 GAP con estado; 14,93 % merma y 10,85 % rechazo con una sola fórmula |

El guion detallado paso a paso (con ampliación) está en `README.md` → «Guion de demo».
