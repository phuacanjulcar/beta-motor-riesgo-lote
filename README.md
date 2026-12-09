# Motor de riesgo del lote: DEMO

**SI605U Arquitectura Empresarial · UNI-FIIS · Grupo 03 · Caso Complejo Agroindustrial Beta (arándano)**

Prototipo académico (no es para producción) de una web privada con machine learning que:

1. **Detecta datos no confiables**: temperaturas o tiempos raros (reglas + Isolation Forest) → alerta.
2. **Predice por pallet** la probabilidad de rechazo y el % de merma, con semáforo **VERDE / AMARILLO / ROJO** y las 3 razones principales en frases simples (SHAP).
3. **Hereda el resultado del pallet a sus cajas** (genealogía lote → pallet → cajas → contenedor).
4. **Bandeja de alertas:** Calidad revisa todas las alertas en una sola pantalla, las confirma o descarta y ve el historial de decisiones.
5. **¿Dónde se pierde la fruta?:** el panel reparte la pérdida estimada por etapa y por fundo.
6. **Trazabilidad:** indica en qué etapa (E1 a E7) está cada lote, con su origen (fundo) y su destino (mercado). Incluye un mapa de etapas y un mapa del Perú por fundo.

> La demo tiene un "ahora" fijo (1 de diciembre de 2025, 12:00): los lotes cosechados en las últimas horas siguen en curso y se reparten entre las etapas; el resto ya fue despachado.

> ⚠️ **TODOS LOS DATOS SON SINTÉTICOS.** Se generan con semilla fija a partir de reglas del caso (umbral de 45 min de corte a túnel, ~0,3 % de pérdida por hora antes de enfriar, pulpa objetivo de -0,5 °C a 0,5 °C, rechazo base de 3 % a 6 %). No representan operaciones reales de Beta.

> **El sistema solo recomienda.** No existe un botón ni un endpoint para "liberar lote". Calidad solo puede **Confirmar** o **Descartar** una alerta, y se guarda el usuario y la hora (PR-06).

> 🤝 **¿Va a colaborar?** Lea [CONTRIBUTING.md](CONTRIBUTING.md): roles, cómo reportar con las plantillas, ramas y Pull Requests, y cómo medir cambios en el modelo.
>
> 📘 **¿Es nuevo en el proyecto?** Lea primero la [Guía del proyecto](docs/GUIA_DEL_PROYECTO.md): mapa de carpetas, diagramas de cómo se conecta todo, API, modelo de datos, recetas para hacer cambios y solución de problemas.

## Requisitos

- Docker con el plugin **Docker Compose v2** (`docker compose version` debe responder).
  - En Ubuntu: `sudo apt install docker-compose-v2` y agregar su usuario al grupo docker (`sudo usermod -aG docker $USER`, luego cerrar sesión y volver a entrar).
- ~3 GB libres para las imágenes. Solo se necesita internet la primera vez (para descargar imágenes y paquetes); después funciona sin conexión.

## Levantar

**Antes de la primera vez**, cree el archivo `.env` (no se sube al repositorio) con una clave propia para firmar las sesiones. Sin `JWT_SECRET` la API **no arranca** y `docker compose` se detiene con un aviso:

```bash
cp .env.example .env        # y edite JWT_SECRET (16 caracteres o más); por ejemplo con:  openssl rand -hex 32
```
En PowerShell: `Copy-Item .env.example .env` y reemplace `CAMBIE_ESTA_CLAVE` por una cadena propia (la clave de ejemplo se rechaza).

```bash
docker compose up --build
```

La primera vez tarda unos minutos (descarga e instalación). Al arrancar, la API crea las tablas, siembra los usuarios, genera los datos sintéticos, entrena los modelos y guarda las predicciones (~30 s). Cuando vea `Uvicorn running`, abra:

- Web: <http://localhost:3000>
- API (documentación interactiva): <http://localhost:8000/docs>
- PostgreSQL: `localhost:5433` desde su equipo (base `beta`, usuario `beta`, clave `beta`; el 5433 evita chocar con un PostgreSQL local en el 5432)

Variables de entorno (`.env`): `JWT_SECRET` (**obligatoria**), `DATABASE_URL` y `CORS_ORIGINS` (orígenes permitidos por CORS; por defecto `http://localhost:3000` y `http://localhost:5173`, nunca `*`; la web empaquetada llama a la API por el mismo origen vía nginx y no lo necesita).

La web ya viene compilada en `web/dist` (así Docker no descarga Node ni paquetes npm). Si cambia el código de `web/src`, vuelva a compilarla antes de levantar: `cd web && npm install && npm run build`.

Para empezar de cero (regenerar todo): `docker compose down -v && docker compose up --build`.

Si `docker compose build` falla con `additional privileges requested: pass "--allow=fs.read=..."` (Docker Desktop en Windows, buildx bake), desactive bake: `COMPOSE_BAKE=false docker compose up --build` (en PowerShell: `$env:COMPOSE_BAKE="false"; docker compose up --build`).

## En Windows

1. Instale **Docker Desktop** (https://www.docker.com/products/docker-desktop/) con la opción **WSL 2** activada y reinicie. La virtualización debe estar habilitada en la BIOS; si Docker Desktop no arranca, revise eso primero.
2. Instale **Git for Windows** (https://git-scm.com/download/win).
3. Abra Docker Desktop y espere a que diga *Engine running*.
4. En **PowerShell**:
   ```powershell
   git clone https://github.com/USUARIO/beta-motor-riesgo-lote.git
   cd beta-motor-riesgo-lote
   Copy-Item .env.example .env   # y ponga su propia clave en JWT_SECRET
   docker compose up --build
   ```
5. Abra http://localhost:3000.

Notas:
- El repositorio fuerza saltos de línea LF (`.gitattributes`); no lo cambie, porque los archivos se copian a contenedores Linux.
- Si aparece *port is already allocated* en el 5432, hay un PostgreSQL instalado en Windows: deténgalo desde *Servicios* o cambie en `docker-compose.yml` la línea `"5432:5432"` por `"5433:5432"`.
- Para cambiar la web hace falta **Node.js 18 o superior**; después de editar `web\src` ejecute `cd web; npm install; npm run build` y suba también `web/dist`.

## Usuarios de prueba

Se crean automáticamente al levantar el sistema, iguales en cada copia del repositorio.

| Cargo que representa | Usuario | Contraseña | Qué ve / puede hacer |
|---|---|---|---|
| Gerencia General | `gerencia` | `demo123` | Panel, lotes, etapas, mapa, modelo, brechas, merma y rechazo, calidad del dato, cadena de frío (precisión y exportación) y botón **Recalcular** |
| Jefatura de Calidad | `calidad` | `demo123` | Lo de lectura y **Confirmar / Descartar** alertas (también cerrar alertas de frío, STK-04) |
| Supervisión de Planta | `planta` | `demo123` | Lo de lectura y **cerrar alertas de frío** con su causa (STK-03) |
| Data Steward | `datasteward` | `demo123` | Lo de lectura, **Importar** la captura diaria y **Correspondencias** (aprobar o descartar las sugerencias de AI-M03) |

> Son credenciales de **demo**, iguales en cada copia (las siembra `api/bootstrap.py`; no hay pantalla para cambiarlas). Nadie puede liberar un lote: ningún rol tiene esa acción. No publique esta demo en internet sin cambiar las contraseñas sembradas y la `JWT_SECRET`.

## Guion de demo (5 minutos)

1. **(0:30) Contexto:** login como `gerencia`. En el aviso amarillo se lee que los datos son sintéticos. El pie fijo dice: "El sistema recomienda; la liberación del lote la decide Calidad."
2. **(1:00) Panel:** % de pallets en riesgo, rechazo estimado frente a la meta de 2 % (y la línea base de 3 % a 6 %), merma estimada, alertas abiertas y gráficos por fundo (Olmos, Pacora, Jayanca, Ica). Debajo, **"¿Dónde se pierde la fruta?"**: la pérdida estimada por etapa (espera antes del túnel y cámara, más el descarte en selección), por fundo.
3. **(0:45) DEMO-OK:** Lotes → chip `DEMO-OK`. Semáforo **VERDE**; razones: llegó al túnel en 30 min y pulpa en rango.
4. **(0:45) DEMO-ESPERA:** semáforo **ROJO**; razón principal: "Esperó 120 min antes del túnel (umbral 45 min)". Muestre la genealogía: las 12 cajas heredan el rojo (clic en una caja → "hereda el resultado de su pallet").
5. **(0:45) DEMO-FRIO:** semáforo **ROJO**; razón: "Pulpa promedio de 2,0 °C en cámara". En el gráfico, la línea queda sobre la franja verde objetivo.
6. **(1:00) DEMO-SENSOR:** aviso **"Dato no confiable"**; en el gráfico hay puntos morados (sensor fijo en -4,8 °C). Salga y entre como `calidad`: se abre la **bandeja de Alertas**. Abra DEMO-SENSOR y pulse **Confirmar** con un comentario: queda registrado con usuario y hora. Entre como `planta`: no aparecen los botones (y la API responde 403).
7. **(0:30) Etapas y Mapa:** en **Etapas** pulse una etapa (por ejemplo E3) para ver solo sus lotes. En **Mapa**, pase el cursor por un fundo: la ficha se eleva y muestra sus lotes en curso, etapas y destinos.
8. **(1:00) Cadena de frío (datos importados):** con `datasteward` importe el EJEMPLO; en **Cadena de frío**, punto CAM-OLM-01: AI-M02 avisa hacia las 02:50 y la regla de umbral a las 04:25 («ML anticipó 95 min»). Diga que **AI-M02 es un método estadístico robusto (mediana y MAD), no un modelo entrenado**, y que la regla de umbral es el respaldo y no se aplica en el túnel. Entre como `planta` y cierre la alerta: **Confirmar** con la causa «Compresor»; se actualiza la precisión y puede exportar las etiquetas. Ni la alerta ni su cierre cambian el estado de Calidad.
9. **(0:15) Sobre el modelo:** "de cada 10 lotes rechazados, el modelo avisó de X", falsas alarmas por cada 100 lotes y error medio de merma. Comparación entre regresión logística y Random Forest.

### Ampliación del guion con los datos importados (≈ 4 min más)

10. **(0:45) Calidad del dato y HOLD heredado:** en **Calidad del dato**, DQ-01…DQ-07 y GR-07; en **Estado de Calidad**, el pallet de GR-07 aparece en HOLD heredado. Los datos con fallas se cargan y se **marcan**, nunca se corrigen ni se borran.
11. **(0:45) Lotes y trazabilidad:** busque por código local (`PAL-OLM-1014-006`, una caja o un contenedor); el lote importado sale con riesgo «sin estimar». En el detalle, la genealogía y las etapas E1–E7 cubiertas.
12. **(0:45) Correspondencias (`datasteward`):** AI-M03 propone el lote correcto en primer lugar para los 6 códigos escritos a mano y dice «sin candidato confiable» para `OLM9-1014-J77`. Apruebe uno con **Aprobar #1**: solo así se crea la ReferenciaLocal (DO-07); el lote se encuentra después buscando ese código en **Lotes**. AI-M03 es un método de similitud, no un modelo entrenado.
13. **(1:00) Brechas y Merma y rechazo:** **Brechas** lista las 19 GAP del Gap Register con su estado y su indicador (SM-01 con el tiempo real medido, SM-02, SM-03, SM-06). **Merma y rechazo**: % merma = Σ merma_kg ÷ Σ kg cosechados, % rechazo = kg RECHAZADO ÷ kg cosechados, por etapa E1–E7, tipo M1–M4 (A-06) y fundo; el reparto de 0,3 %/h del Panel está rotulado «estimado [DE]».

## Pantallas y brechas que atienden

| Pantalla | Ruta | Roles | GAP |
|---|---|---|---|
| Panel | `/panel` | gerencia | B05 |
| Importar | `/importar` | data_steward | A01 · T08 |
| Correspondencias | `/correspondencias` | data_steward | B01 · D01 · D03 |
| Cadena de frío | `/cadena-de-frio` | todos | B02 · B04 · T01 · T04 · T06 |
| Estado de Calidad | `/estado-calidad` | todos | D02 · D03 |
| Calidad del dato | `/calidad-del-dato` | todos | D02 · D03 |
| Brechas | `/brechas` | todos | las 19 GAP |
| Merma y rechazo | `/merma-rechazo` | todos | B05 · B02 |
| Lotes | `/lotes` | todos | B01 · B02 · D01 · A02 |
| Detalle del lote | `/lotes/:id` | todos | B02 · D01 · A02 |
| Alertas | `/alertas` | todos | B04 |
| Etapas | `/etapas` | todos | B02 |
| Mapa | `/mapa` | todos | B02 |
| Sobre el modelo | `/modelo` | todos | B05 · T06 |

Fuera del alcance de esta demo: A03, T02, T03, T05, T07 (infraestructura) y B03 (decisión del Board).

## Pruebas

```bash
docker compose run --rm api pytest -q api/tests
```

Para que corran también las pruebas que leen archivos del repositorio (README, compose, `.env.example`), móntelos: `docker compose run --rm -v ./docker-compose.yml:/app/docker-compose.yml:ro -v ./.env.example:/app/.env.example:ro -v ./README.md:/app/README.md:ro api pytest -q api/tests`; sin el montaje se omiten esas pocas pruebas.

Las pruebas (usan su propia base SQLite temporal) cubren la demo original (casos DEMO, herencia a cajas, permisos, trazabilidad, merma y alertas) y la Fase 1 (`api/tests/test_fase1.py`: ids, zonas horarias, DO-04 y DO-07). En concreto:
- los 4 casos DEMO dan el resultado esperado;
- el pallet hereda su estado a sus cajas;
- el rol `planta` no puede decidir alertas (403) y no existe una operación para "liberar";
- trazabilidad: cada etapa aparece una sola vez en el detalle, el lote indica su etapa actual, origen y destino, y el mapa de etapas cuadra con la lista filtrada.

## Identidad, tiempo y migraciones (Fase 1)

- **`lot_id`** es un ULID con prefijo de fundo (p. ej. `OLM01-01KB9…`, 32 caracteres), único e inmutable. El **`codigo_local`** es lo que se escribe en origen (solo en lotes de cosecha). El **`alias_id`** conserva el id de la demo anterior (`PAL-00001-A`, `DEMO-OK`…): los enlaces `/lotes/DEMO-OK` siguen funcionando y la web muestra el alias, con el `lot_id` en el detalle.
- Todas las horas se guardan en **UTC con zona (timestamptz)** y la web las muestra en hora de Lima. Una hora sin zona se rechaza al guardar.
- **DO-04 `resultado_calidad`** y **DO-07 `referencia_local`** existen y son de solo lectura (`GET /calidad`, `GET /lotes/{id}/calidad`, `GET /referencias-locales`): ninguna ruta puede cambiar el estado de Calidad (PR-06).
- **Migraciones con Alembic** (`alembic/versions`). Al arrancar, la API aplica las migraciones en una base vacía o marca la versión si las tablas ya vienen de `db/schema.sql`. Para cambiar el esquema: edite `api/models.py`, genere la migración (`alembic revision --autogenerate -m "..."`) y regenere `db/schema.sql`.
- Si viene de una versión anterior a la Fase 1, **los ids cambian de formato**: recree la base con `docker compose down -v && docker compose up -d --build` (los datos sintéticos se regeneran con la misma semilla).

## Importar la captura diaria (Fase 2)

Con el usuario `datasteward`, pantalla **Importar** (o `POST /import`):

- **Plantilla:** `Beta_Captura_Diaria_PLANTILLA.xlsx` se descarga desde la misma pantalla (`GET /import/plantilla`) y se acepta **tal cual**: la hoja *Instrucciones* se ignora, las 8 hojas DO-01…DO-08 se reconocen por su nombre y sus columnas por su encabezado (fila 2; los datos desde la fila 3). Una plantilla sin filas responde «Sin datos», no un error.
- **Formatos:** un `.xlsx` con las 8 hojas, o un `.csv` por hoja (el archivo se llama como la hoja: `Lotes.csv`, `Eventos.csv`…).
- **Nada se borra ni se corrige en silencio.** Toda fila leída queda registrada (`import_fila`) con sus valores originales y sus hallazgos. Pasa a las tablas si cumple las reglas duras; si no, queda *no cargada* con su regla (DQ-02 huérfano, DQ-03 evento incompleto, DQ-06 `event_id` duplicado…). Las fallas blandas se cargan **con marca** (p. ej. una decisión de Calidad que no es de STK-04, DQ-04; o 36 lecturas sin zona horaria, DQ-05, que se guardan suponiendo hora de Lima [DE] y quedan marcadas).
- **Idempotente:** el mismo archivo no se vuelve a cargar; una fila ya existente e idéntica se omite; si existe pero cambió, **no se sobrescribe** (se reporta como conflicto).
- **Qué hace con el ejemplo** (`Beta_Captura_Diaria_EJEMPLO.xlsx`, datos simulados con fallas a propósito): lee 20 lotes, 61 eventos, 15 relaciones, 7 resultados de Calidad, 5 349 lecturas, 2 contenedores, 7 códigos sin vincular y 1 excepción. Carga 5 458 filas y deja 4 *no cargadas* (2 × DQ-03, 1 × DQ-06, 1 × DQ-02) más 37 *con marca*. La evaluación de DQ-01…DQ-07 y GR-07 está en la pantalla **Calidad del dato** (Fase 3).
- Los lotes importados **no entran al modelo de riesgo** (AI-M04 se entrena solo con los datos sintéticos) ni tienen semáforo.

## Calidad del dato (Fase 3)

Pantalla **Calidad del dato** (todos los roles; GAP-D02 y GAP-D03) y endpoints de solo lectura `GET /dq`, `GET /dq/hallazgos`, `GET /dq/export.csv` (todos aceptan `?import_id=` para limitar a una importación). Módulo: `api/dq.py`.

- **Tabla de reglas:** DQ-01…DQ-07 y GR-07, cada una *Cumple* / *n hallazgos* / *Sin datos* (si aún no se importó nada).
- **Detalle:** regla, objeto (DO-xx), **hoja y fila del Excel** (la fila 1 es la descripción y la 2 los encabezados; los datos empiezan en la 3), referencia (ID) y qué pasó. Las lecturas sin zona horaria (DQ-05) se agrupan en un hallazgo con rango de filas y cantidad. Se exporta a CSV.
- **Con el EJEMPLO:** DQ-01 cumple · DQ-02 ×1 (Genealogia fila 17) · DQ-03 ×2 (Eventos filas 11 y 51) · DQ-04 ×1 (Calidad fila 9) · DQ-05 ×1 grupo de 36 lecturas (Lecturas filas 2346–2451) · DQ-06 ×1 (Eventos fila 58) · DQ-07 ×1 (Calidad fila 9) · GR-07 ×1 (Eventos fila 62). DQ-07 y GR-07 no vienen de la carga sino de la herencia de HOLD sobre la genealogía.
- **DQ-06:** el `event_id` duplicado no se carga dos veces; queda marcado en `import_fila` y se reporta.
- **Solo informa (PR-06):** no corrige datos ni cambia ningún estado de Calidad.
- **Pendiente [DE]:** el «tramo sin lectura > 3 intervalos» de DQ-05 lo marcará AI-M01 (SILENCIO) en la Fase 6.

## Estado de Calidad efectivo y HOLD heredado (Fase 4)

Pantalla **Estado de Calidad** (todos los roles) y, en el detalle y la lista de lotes, una etiqueta **Estado de Calidad (STK-04) · solo lectura** separada del semáforo del modelo, que ahora se rotula **«Riesgo estimado (AI-M04) · no es estado de Calidad»**. Módulo: `api/estado.py`. Endpoints: `GET /calidad/estados` (filtros `estado`, `heredado`) y, en `GET /lotes/{id}` y `GET /lotes/{id}/calidad`, el bloque `calidad` / `estado_efectivo`.

- **Solo lectura (PR-06):** ninguna ruta escribe el estado de Calidad (hay una prueba que lo comprueba). El estado lo decide STK-04 fuera de la app.
- **Estado propio** = última decisión con autoridad (rol STK-04). Sin decisión: PENDIENTE. Una decisión de otro rol se muestra pero no cuenta (DQ-04).
- **HOLD heredado:** los descendientes (SPLIT/MERGE y sus cajas) de un lote en HOLD siguen en HOLD hasta que STK-04 decida sobre ellos con una decisión posterior; una liberación de otro rol o anterior al HOLD no los libera. Un RECHAZADO propio no se pisa.
- **Con el EJEMPLO:** el pallet PAL-OLM-1014-004 (el de GR-07, evento EV-1015-0059) se ve en **HOLD heredado** de SEL-OLM-1014-R04 (QA-0004), con la liberación de QA-0007 (STK-05) señalada como no válida.
- **Los datos sintéticos** traen resultados de Calidad (mayoría LIBERADO, algunos RECHAZADO y 6 HOLD): sus descendientes también se muestran en HOLD heredado. Los 4 casos DEMO no tienen decisión de Calidad, así que muestran PENDIENTE y su riesgo estimado no cambia.
- El semáforo de AI-M04 **nunca** cambia el estado de Calidad ni pone un lote en HOLD.

## Trazabilidad completa (Fase 5)

Lista **Lotes** y detalle de cada lote (cualquier tipo: cosecha, proceso o pallet). Módulo `api/trazabilidad.py`; endpoints nuevos `GET /contenedores` y `GET /contenedores/{id}`; `GET /lotes` acepta `tipo` (`TODOS`, `COSECHA`, `PROCESO`; por defecto solo pallets) y `q` busca por **lot_id, alias, código local, caja o contenedor**. Todo es de solo lectura.

- **Lotes importados en la lista:** salen con el riesgo **«sin estimar»** (no tienen predicción: AI-M04 solo se entrena con datos sintéticos) y al final del orden; hay un filtro «Sin estimar». Ejemplo: buscar `PAL-OLM-1014-004` encuentra el pallet de GR-07, que además se ve en HOLD heredado.
- **Detalle:** ancestros y descendientes (GR-03) con el kg aportado, lotes de cosecha de origen, contenedor y destino, línea de tiempo del linaje con rol y fuente, etapas E1–E7 cubiertas, y el tiempo real de la consulta (**SM-01**, objetivo ≤ 35 min).
- **Cadena de frío** (túnel → cámara → contenedor): mín, máx y minutos con el promedio de sensores sobre 2,0 °C. En los datos sintéticos las lecturas ya traen su lote; las importadas **no**, y se asignan al pallet por el punto y las horas de sus eventos E6/E7 **[DE]**. Los minutos sobre el umbral son informativos: la regla de alerta (> 2,0 °C durante ≥ 15 min en cámara o contenedor) llega en la Fase 6.
- **Huérfanos** (DQ-02): un lote de proceso o pallet sin padre se marca en rojo (en el EJEMPLO, PAL-OLM-1014-006).
- **Contenedor ↔ cosecha:** `GET /contenedores/{id}` da sus pallets y los lotes de cosecha de origen; el detalle de una cosecha lista sus contenedores.

## Cadena de frío: AI-M01, AI-M02 y regla de umbral (Fase 6)

Pantalla **Cadena de frío** (todos los roles; `Recalcular` solo para data steward y calidad) y endpoints `GET /frio/puntos`, `/frio/serie?punto=`, `/frio/alertas`, `POST /frio/recalcular`. Módulos: `ml/features.py` (AI-M01), `ml/m02.py` (AI-M02), `api/frio.py` (regla y orquestación). Se calcula solo al importar. **Solo evalúa lecturas importadas**; los datos sintéticos siguen con AI-M04 e Isolation Forest.

- **AI-M01 completo:** además de valor imposible, sensor pegado y sin dato, marca `SALTO_IMPOSIBLE` (> 3 °C entre dos lecturas seguidas en cámara o contenedor [DE]; en el túnel un salto es una carga normal), `HORA_SIN_ZONA` y `SILENCIO` (> 3 intervalos sin lectura de un equipo). Las marcas **nunca modifican `valor_c`**.
- **Regla de umbral (siempre activa, es el respaldo):** mediana de los sensores sanos de un punto **> 2,0 °C durante ≥ 15 min, solo en cámara y contenedor, no en el túnel**. No depende de AI-M02.
- **AI-M02 — se presenta como un método estadístico robusto (mediana y MAD), no como un modelo entrenado** (versión `AI-M02-robusto-v1`): no aprende de etiquetas ni de datos históricos. En cámara y contenedor, puntaje = desviación (z con mediana y MAD) de la mediana de sensores respecto a la referencia previa del propio punto; anomalía = z ≥ 3 en 3 lecturas seguidas. En el túnel vigila el `PREFRIO_LENTO` (la curva de cada carga a los 90 min contra la mediana de las demás cargas). Guarda puntajes con su versión en `lectura_score`.
- **Alertas** (DO-08, tabla `excepcion_operativa`, origen `REGLA` o `AI-M02`): `UMBRAL_TEMPERATURA`, `ANOMALIA_SUGERIDA` (una por episodio), `PREFRIO_LENTO`, con explicación, los pallets presentes en el punto (por sus eventos E6/E7) y, en la regla, «ML anticipó X min».
- **Si AI-M02 falla,** la regla sigue y la pantalla avisa que AI-M02 no está disponible.
- **No cambia la Calidad (PR-06):** ni la alerta ni AI-M02 cambian el estado de Calidad ni ponen un lote en HOLD; los pallets presentes son solo informativos (hay una prueba que lo comprueba).
- **Con el EJEMPLO:** en CAM-OLM-01, AI-M02 detecta la deriva desde las 02:40 del 15/10 (hora de Lima) y avisa a las 02:50; la regla avisa a las 04:25 (anticipo de 95 min desde el aviso, 105 desde que empezó la desviación). `PREFRIO_LENTO` en TUN-OLM-01 (la carga de las 21:10 del 14/10). **Ninguna otra alerta**: el pico suelto de CAM-OLM-02, sus 36 lecturas sin zona, el silencio de CAM-ICA-01 y los contenedores quedan marcados pero no alertan.
- **Migración 0003:** renombra las columnas de DO-05 (`equipo`→`equipo_id`, `valor`→`valor_c`, `fecha_hora`→`ocurrido_en`) sin perder datos, agrega columnas a DO-08 y crea `lectura_score`.

## Cierre de alertas de frío y etiquetas (Fase 7)

En la pantalla **Cadena de frío**, cada alerta abierta la cierran **STK-03 (usuario `planta`)** o, opcionalmente, **STK-04 (`calidad`)**: resultado `CONFIRMADA` o `DESCARTADA`, **causa** de una lista (compresor, puerta abierta, sensor, carga caliente, otro; con «otro» el comentario es obligatorio) y comentario. Endpoints: `POST /frio/alertas/{id}/cierre`, `GET /frio/precision`, `GET /frio/export?formato=csv|xlsx&solo=etiquetas|alertas`. Migración 0004.

- **Quién puede:** solo `planta` y `calidad`. `gerencia` y `data_steward` reciben 403 (gerencia sí ve la precisión y exporta).
- **La etiqueta queda con usuario, rol y fecha** y **no se puede cambiar** (un segundo cierre responde 409). Recalcular la cadena de frío no reabre lo ya etiquetado.
- **Precisión = confirmadas ÷ (confirmadas + descartadas)**, total y por origen (regla de umbral vs AI-M02).
- **Exportación** de etiquetas (alertas cerradas) o de todas las alertas, en CSV (UTF-8 con BOM) o XLSX.
- **AI-M02 no se entrena con estas etiquetas:** hoy solo miden qué tan útiles son sus avisos (es un método estadístico, no un modelo entrenado).
- **No cambia la Calidad (PR-06):** cerrar una alerta no cambia el estado de Calidad de ningún lote.

## Brechas, indicadores y merma/rechazo (Fase 8)

- **Gap Register:** `docs/gap_register.csv` es el índice consolidado B/C/D v0.3 tal como se recibió (19 GAP: B01–B05, D01–D03, A01–A03, T01–T08). La app lo lee sin cambiar IDs, nombres, prioridad ni decisión (también va dentro de la imagen de la API).
- **Estado de la app = columna aparte** (no existe en el register): `atendida`, `con hallazgos` (los datos cargados incumplen el indicador), `fuera del alcance` (infraestructura: A03, T02, T03, T05, T07; decisión del Board: B03) o `sin datos`.
- **Pantalla Brechas** (`GET /brechas`, todos los roles, solo lectura): cada GAP con su indicador calculado sobre lo cargado y la pantalla que lo atiende. Cada pantalla muestra «Brechas que atiende: GAP-…».
- **Indicadores** (`GET /indicadores`): SM-01 historial de un lote (meta ≤ 35 min; se muestra el tiempo real medido en ms), SM-02 pallets con E1–E7 en su linaje (≥ 85 %), SM-03 hijos sin padre, SM-06 mermas con etapa y tipo (100 %). Usan los datos importados si los hay; si no, los sintéticos.
- **Merma y rechazo** (`GET /kpi/merma`, pantalla *Merma y rechazo*): `% merma = Σ merma_kg ÷ Σ kg cosechados`; `% rechazo = kg de lotes RECHAZADO ÷ kg cosechados`. Por etapa E1–E7, por tipo M1–M4 y por fundo según el `kg_aportado` de la genealogía (un lote sin padre queda «sin origen»). Tipos según A-06: M1 Pérdida de peso (E1, E2, E5, E6), M2 Descarte por calibre o defectos (E3), M3 Retención por inocuidad (E4), M4 Rechazo o devolución en destino (E7); si un evento trae un tipo que no corresponde a su etapa se muestra como hallazgo, sin corregirlo.
- **«estimado [DE]»:** el reparto del Panel «¿Dónde se pierde la fruta?» (≈0,3 % por hora antes de enfriar) es un supuesto, no una medición; los datos sintéticos no traen `merma_kg`.
- **No cambia la Calidad (PR-06):** estos endpoints no escriben nada.

## Correspondencias con AI-M03 (Fase 9)

- **Qué resuelve:** los códigos escritos a mano que llegan en la hoja `CodigosSinVincular` (sin `lot_id`). La pantalla **Correspondencias** (solo `data_steward`) muestra, para cada uno, hasta 3 lotes de cosecha candidatos con su confianza.
- **AI-M03 es un método de similitud por reglas, no un modelo entrenado** (`ml/m03.py`, versión `AI-M03-reglas-v1`): normaliza el código (mayúsculas, sin espacios ni guiones), lo separa en prefijo de fundo · n.º de fundo · día-mes · secuencia y lo combina con fundo, kg, fecha y variedad. Solo se ofrecen candidatas con confianza ≥ 0,6; si ninguna llega, la pantalla dice «sin candidato confiable».
- **Solo el Data Steward crea DO-07:** `POST /correspondencias/{id}/aprobar` (con el `lot_id` de una candidata propuesta) es la única ruta que crea una `ReferenciaLocal`, con `aprobado_por` y `aprobado_en`. `POST /correspondencias/{id}/ninguno` descarta el código sin crear nada. Una decisión no se cambia (409). Los demás roles reciben 403.
- **Con el archivo de ejemplo:** los 6 códigos escritos a mano tienen su lote correcto en primer lugar; `OLM9-1014-J77` queda «sin candidato confiable».
- **No cambia la Calidad (PR-06)** ni escribe en OT. Un lote ya aprobado no se vuelve a ofrecer a otro código.
- Migración `0005` (auditoría de la decisión en `codigo_sin_vincular`).

## Estructura

```
data/   generador de datos sintéticos (semilla fija, 4 casos DEMO)
ml/     variables, anomalías (reglas + Isolation Forest), modelos, SHAP y métricas
api/    FastAPI + SQLAlchemy + JWT; bootstrap al iniciar; tests/
web/    React + Vite + TypeScript + Tailwind + Recharts (nginx en Docker)
db/     schema.sql (tablas en PostgreSQL)
alembic/ migraciones del esquema
docs/   arquitectura.md y GUIA_DEL_PROYECTO.md (guía completa con diagramas)
```

Desarrollo sin Docker (opcional): `DATABASE_URL=sqlite:///./beta_demo.db python -m api.bootstrap && uvicorn api.main:app` y en `web/`: `npm install && npm run dev`.

## Limitaciones

- Datos **100 % sintéticos**: las métricas solo muestran que el flujo funciona, no la precisión real.
- Modelo simple con 5 variables; umbrales del semáforo fijados a mano (ROJO ≥ 25 %, AMARILLO ≥ 8 %).
- Cajas simplificadas (12 por pallet); sin integración con sensores ni con un ERP reales.
- Login básico para la demo: usuarios sembrados, sin gestión de usuarios, sin HTTPS y sin cierre de sesión en el servidor (el token vence a las 8 horas).
- AI-M02 (cadena de frío) y AI-M03 (correspondencias) son **métodos estadísticos / de similitud por reglas, no modelos entrenados**; sus umbrales (z ≥ 3, confianza ≥ 0,6, pesos) los fijó el equipo y deben validarse con datos reales y con Calidad / el Data Steward.
- Los datos importados provienen de un archivo de ejemplo con fallas puestas a propósito: los estados «con hallazgos» de Brechas son esperables ahí y no miden la operación real.
- Los supuestos marcados **[DE]** (por ejemplo ≈0,3 % de pérdida por hora de espera) son estimaciones, no mediciones.
- La web se compila fuera de Docker: tras editar `web/src`, recompile `web/dist` (Node 18+) y vuelva a construir la imagen `web`.

**Siguiente paso:** un piloto con datos reales de un fundo, un túnel y una cámara para recalibrar el modelo y los umbrales con Calidad.
