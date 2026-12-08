# Guía del proyecto: Motor de riesgo del lote (AC-06)

> Demo académica SI605U · UNI-FIIS · Grupo 03 · Caso Complejo Agroindustrial Beta (arándano).
> **Todos los datos son sintéticos.** El sistema **solo recomienda**: la liberación del lote la decide Calidad (PR-06).

Esta guía sirve para que cualquier integrante entienda el proyecto completo sin leer todo el código: qué hace, cómo se conectan las piezas, dónde está cada cosa y cómo cambiarla.

**Contenido**
1. [Arranque en 3 minutos](#1-arranque-en-3-minutos)
2. [Qué hace el sistema](#2-qué-hace-el-sistema)
3. [Mapa general](#3-mapa-general)
4. [Mapa de carpetas y archivos](#4-mapa-de-carpetas-y-archivos)
5. [Qué pasa al encender](#5-qué-pasa-al-encender)
6. [Modelo de datos](#6-modelo-de-datos)
7. [El proceso del lote y la genealogía](#7-el-proceso-del-lote-y-la-genealogía)
8. [Machine learning paso a paso](#8-machine-learning-paso-a-paso)
9. [API](#9-api)
10. [Web: páginas y roles](#10-web-páginas-y-roles)
11. [Recorrido de una petición](#11-recorrido-de-una-petición)
12. [Cómo cambiar cosas (recetas)](#12-cómo-cambiar-cosas-recetas)
13. [Pruebas](#13-pruebas)
14. [Problemas frecuentes](#14-problemas-frecuentes)
15. [Glosario](#15-glosario)

---

## 1. Arranque en 3 minutos

Requisito: **Docker** (en Windows, Docker Desktop con WSL 2). Nada más.

```bash
git clone <url-del-repo>
cd <carpeta-del-repo>
docker compose up --build
```

Cuando aparezca `Uvicorn running`, abra **http://localhost:3000**.

| Cargo | Usuario | Contraseña |
|---|---|---|
| Gerencia General | `gerencia` | `demo123` |
| Jefatura de Calidad | `calidad` | `demo123` |
| Supervisión de Planta | `planta` | `demo123` |

Comandos del día a día:

| Para… | Comando |
|---|---|
| Encender en segundo plano | `docker compose up -d` |
| Apagar (conserva los datos) | `docker compose down` |
| Apagar y borrar los datos (se regeneran al encender) | `docker compose down -v` |
| Ver qué hace la API | `docker compose logs -f api` |
| Correr las pruebas | `docker compose run --rm api pytest -q api/tests` |

---

## 2. Qué hace el sistema

Problema del caso: **el lote pierde su identidad y la temperatura no se vincula al lote; no se sabe dónde se pierde fruta.**

| Función | Qué hace | Dónde se ve |
|---|---|---|
| Datos no confiables | Marca lecturas de temperatura raras (valor imposible, sensor pegado, tramo sin lectura, señal atípica) | Alertas, detalle del lote |
| Riesgo por pallet | Probabilidad de rechazo y % de merma, semáforo VERDE / AMARILLO / ROJO y razones en frases simples | Lotes, detalle |
| Herencia | El resultado del pallet pasa a sus cajas | Detalle (genealogía) |
| Trazabilidad | En qué etapa E1–E7 está cada lote, su origen y su destino | Etapas, detalle, mapa |
| Dónde se pierde la fruta | Pérdida estimada por etapa y por fundo | Panel |
| Decisión de Calidad | Confirmar o descartar una alerta, con usuario y hora | Alertas, detalle |

Lo que **no** hace, a propósito: no libera lotes. No existe botón ni endpoint para eso.

---

## 3. Mapa general

```mermaid
flowchart LR
    subgraph Campo["Campo (simulado)"]
        G["data/sintetico.py<br/>genera lotes, eventos,<br/>genealogía y temperaturas"]
    end
    subgraph DB["PostgreSQL :5432"]
        T[("lote · evento_lote · genealogia_lote<br/>caja · contenedor · lectura_temperatura<br/>alerta · prediccion · decision_calidad")]
    end
    subgraph ML["Python ML (ml/)"]
        F["features.py<br/>variables por pallet"]
        A["anomalias.py<br/>reglas + Isolation Forest"]
        M["modelo.py<br/>Reg. logística vs Random Forest<br/>+ SHAP → razones"]
    end
    subgraph API["FastAPI :8000 (api/)"]
        R["main.py<br/>JWT + roles<br/>solo consulta (AS-06)"]
    end
    subgraph WEB["Web :3000 (web/)"]
        N["nginx"] --> UI["React<br/>Panel · Lotes · Alertas<br/>Etapas · Mapa · Modelo"]
    end
    G -->|inserta| T
    T --> F --> A
    F --> M
    A -->|alertas| T
    M -->|predicciones| T
    T --> R
    UI -->|/api/...| N -->|proxy| R
```

Tres contenedores (ver `docker-compose.yml`):

| Contenedor | Imagen | Puerto | Qué corre |
|---|---|---|---|
| `db` | postgres:16-alpine | 5432 | Base de datos. Crea las tablas con `db/schema.sql` la primera vez |
| `api` | construida desde `api/Dockerfile` | 8000 | Prepara datos y modelo, luego sirve la API |
| `web` | construida desde `web/Dockerfile` (nginx) | 3000 | Sirve la web ya compilada (`web/dist`) y redirige `/api/*` a la API |

---

## 4. Mapa de carpetas y archivos

```
├── docker-compose.yml      Los 3 contenedores y sus variables
├── .env.example            Variables de entorno (DATABASE_URL, JWT_SECRET)
├── .gitattributes          Fuerza saltos de línea LF (importante en Windows)
├── README.md               Instalación, usuarios y guion de la demo
├── docs/
│   ├── arquitectura.md     Ubicación en la arquitectura (AC-06, AS-06, DO-xx, PR-06)
│   └── GUIA_DEL_PROYECTO.md   Este documento
├── db/
│   └── schema.sql          Tablas en PostgreSQL (generado desde api/models.py)
├── data/
│   └── sintetico.py        Generador de datos sintéticos con semilla fija + casos DEMO
├── ml/
│   ├── features.py         Variables por pallet y marcado de lecturas sospechosas
│   ├── anomalias.py        Detección de datos no confiables
│   └── modelo.py           Entrenamiento, comparación, SHAP, predicciones y alertas
├── api/
│   ├── Dockerfile          Imagen de la API
│   ├── requirements.txt    Librerías de Python (versiones fijas)
│   ├── db.py               Conexión a la base (lee DATABASE_URL)
│   ├── models.py           Tablas como clases (SQLAlchemy) ← fuente de verdad del esquema
│   ├── bootstrap.py        Lo que se ejecuta al encender (ver sección 5)
│   ├── main.py             Todos los endpoints, login JWT y permisos por rol
│   └── tests/              Pruebas automáticas (pytest)
└── web/
    ├── Dockerfile, nginx.conf   Servidor web y proxy hacia la API
    ├── dist/               Web compilada (la usa Docker; se regenera con npm run build)
    └── src/
        ├── main.tsx, App.tsx    Entrada, menú por rol, rutas y pie "El sistema recomienda…"
        ├── api.ts               Llamadas a la API, sesión y formato de números/fechas
        ├── index.css            Estilos base y el efecto 3D del mapa
        ├── components/          Piezas reutilizables
        │   ├── Semaforo.tsx         Etiqueta VERDE / AMARILLO / ROJO
        │   ├── Etapas.tsx           Indicador E1–E7, chip de etapa, origen → destino
        │   ├── DondeSePierde.tsx    Gráfico "¿Dónde se pierde la fruta?"
        │   └── AvisoSintetico.tsx   Aviso de datos sintéticos
        └── pages/               Una página por pantalla (ver sección 10)
```

> La carpeta `.claude/` (si la ve en su copia local) no es parte del sistema: es configuración del asistente de programación que se usó para desarrollar, con rutas de una laptop concreta. Está excluida de git.

### Mapa visual del código (Graphify)

En `graphify-out/` hay un **grafo del código** generado con Graphify: cada función, clase, archivo y sección de la documentación es un nodo, y las líneas muestran quién llama o usa a quién.

- **Para verlo:** abra `graphify-out/graph.html` con doble clic (funciona en Windows, Linux y Mac, sin instalar nada). Puede buscar un nombre, acercarse y arrastrar los nodos.
- **Resumen en texto:** `graphify-out/GRAPH_REPORT.md` lista las piezas más conectadas (`recalcular()`, `lote_detalle()`, `Lote`, `api()`…) y las zonas del sistema.
- **Quién lo actualiza:** el integrante que tiene Graphify instalado (el responsable del repo). Los demás no necesitan instalar nada: solo hacen `git pull` y abren `graph.html`.
- **Cómo se mantiene al día (responsable del repo):**
  ```bash
  git pull                # traer los cambios del grupo
  graphify update .       # reconstruir el mapa (sin IA ni API key, solo lee el código)
  git add graphify-out
  git commit -m "Actualizar mapa del código"
  git push
  ```
  Recomendado: hacerlo antes de cada entrega o exposición, y después de que el grupo suba cambios grandes.
- **Opcional, para cualquiera que quiera actualizarlo en su propia PC** (Windows, Linux o Mac, con Python 3.11.5 a 3.14):
  ```bash
  pip install graphifyy
  graphify hook install   # desde entonces el mapa se actualiza solo en cada commit de esa PC
  ```
- `CLAUDE.md` le indica a Claude Code que consulte este grafo antes de buscar en el código; no afecta a quien no use Claude.

---

## 5. Qué pasa al encender

```mermaid
sequenceDiagram
    participant DC as docker compose
    participant DB as PostgreSQL
    participant API as api (bootstrap.py)
    participant ML as ml/
    DC->>DB: arranca y crea tablas (db/schema.sql)
    DC->>API: arranca cuando la base está "healthy"
    API->>DB: espera conexión (reintenta)
    API->>DB: siembra usuarios gerencia/calidad/planta (si no existen)
    alt base vacía
        API->>DB: data/sintetico.py genera ~5 200 lotes, 24 800 cajas, 56 800 lecturas
    end
    alt sin modelo entrenado
        API->>ML: recalcular()
        ML->>DB: guarda predicciones, alertas y métricas
    end
    API->>API: uvicorn sirve la API en :8000
```

Solo se generan datos y se entrena **si la base está vacía**. Por eso `docker compose down` conserva todo y `docker compose down -v` empieza de cero. Gerencia puede reentrenar en cualquier momento con el botón **Recalcular**; las alertas ya decididas por Calidad se conservan.

---

## 6. Modelo de datos

```mermaid
erDiagram
    LOTE ||--o{ GENEALOGIA_LOTE : "padre / hijo"
    LOTE ||--o{ EVENTO_LOTE : "pasa por E1..E7"
    LOTE ||--o{ CAJA : "pallet contiene"
    CONTENEDOR ||--o{ LOTE : "lleva pallets"
    LOTE ||--o{ LECTURA_TEMPERATURA : "temperatura vinculada"
    LOTE ||--o| PREDICCION : "riesgo del pallet"
    LOTE ||--o{ ALERTA : "excepciones"
    ALERTA ||--o| DECISION_CALIDAD : "confirma / descarta"
    USUARIO ||--o{ DECISION_CALIDAD : "decide"

    LOTE {
        string lot_id PK
        string tipo "COSECHA | PROCESO | PALLET"
        string fundo "origen"
        string destino
        string etapa_actual "E1..E7"
        float descarte_pct "solo PROCESO"
        bool resultado_rechazo "histórico, para entrenar"
        float merma_real_pct "histórico, para entrenar"
    }
    LECTURA_TEMPERATURA {
        string lot_id FK
        string equipo "TUN / CAM / CONT"
        string punto "TUNEL | CAMARA | CONTENEDOR"
        float valor "°C, puede ser nulo"
        string estado "OK | SIN_DATO | FUERA_RANGO"
    }
    PREDICCION {
        string lot_id PK
        float prob_rechazo
        float merma_pct
        string semaforo
        json razones "frases SHAP"
    }
    ALERTA {
        int alerta_id PK
        string tipo
        string origen "REGLA | ISOLATION_FOREST | MODELO"
        string estado "ABIERTA | CONFIRMADA | DESCARTADA"
    }
```

Correspondencia con la arquitectura: `lote` = DO-01, `evento_lote` = DO-02, `genealogia_lote` = DO-03, `lectura_temperatura` = DO-05, `alerta` = DO-08.

**La fuente de verdad del esquema es `api/models.py`.** `db/schema.sql` se genera a partir de ella (ver recetas).

---

## 7. El proceso del lote y la genealogía

```mermaid
flowchart LR
    E1["E1 Cosecha<br/>en fundo"] --> E2["E2 Recepción<br/>y pesaje"] --> E3["E3 Selección"] --> E4["E4 Calidad"] --> E5["E5 Empaque y<br/>paletizado"] --> E6["E6 Prefrío<br/>y cámara"] --> E7["E7 Despacho"]
```

```mermaid
flowchart LR
    C1["COSECHA<br/>COS-00001-1"] -->|MERGE| P["PROCESO<br/>PRO-00001"]
    C2["COSECHA<br/>COS-00001-2"] -->|MERGE| P
    P -->|SPLIT| PA["PALLET<br/>PAL-00001-A"]
    P -->|SPLIT| PB["PALLET<br/>PAL-00001-B"]
    PA --> CJ["12 cajas<br/>heredan el semáforo"]
    PA --> CT["CONTENEDOR<br/>agrupado por destino"]
```

- **Etapa actual** (`lote.etapa_actual`): la etapa más avanzada a la que llegó el lote o alguno de sus descendientes.
- **"Ahora" de la demo**: 1 de diciembre de 2025, 12:00. Lo cosechado en las últimas horas sigue **en curso** (E1–E6); el resto ya fue **despachado** (E7).
- **Origen** = fundo (Olmos, Pacora, Jayanca en Lambayeque; Ica). **Destino** = mercado (Rotterdam, Filadelfia, Shanghái, Southampton).

### Reglas con las que se generan los datos (`data/sintetico.py`)

| Regla del caso | Cómo se aplica |
|---|---|
| Umbral de 45 min de corte a túnel | El riesgo sube con cada minuto por encima de 45 |
| Pérdida ~0,3 % por hora antes de enfriar | Se suma a la merma real y se usa en "¿Dónde se pierde la fruta?" |
| Pulpa objetivo -0,5 °C a 0,5 °C | Fuera de ese rango sube el riesgo; el 8 % de pallets cae en una cámara con problemas |
| Rechazo 3 % a 6 % (línea base) | La tasa resultante queda en ~5,7 % |
| Anomalías a propósito | Sensor pegado (3 %), valor imposible (1,5 %), tramo sin lectura (3 %), sensor errático (2 %) |

### Casos DEMO fijos

| Lote | Qué tiene | Resultado esperado |
|---|---|---|
| `DEMO-OK` | 30 min a túnel, pulpa 0,1 °C | VERDE |
| `DEMO-ESPERA` | 120 min a túnel | ROJO, razón: "Esperó 120 min antes del túnel" |
| `DEMO-FRIO` | Pulpa a 2 °C en cámara | ROJO |
| `DEMO-SENSOR` | Sensor fijo en -4,8 °C | Alerta "dato no confiable" |

Los cuatro están en E6 (cámara), esperando la decisión de Calidad.

---

## 8. Machine learning paso a paso

Todo ocurre en `ml/modelo.py → recalcular()`:

```mermaid
flowchart TD
    A["Cargar lotes, eventos y lecturas"] --> B["marcar_lecturas()<br/>imposible · pegado · sin dato"]
    B --> C["variables_pallet()<br/>min_a_tunel · pulpa_media<br/>horas_fuera_rango · temp_ingreso_tunel"]
    B --> D["anomalias.detectar()<br/>reglas + Isolation Forest"]
    C --> E["Separar por fecha<br/>75 % más antiguo entrena<br/>25 % más reciente prueba"]
    E --> F["Rechazo: Reg. logística vs Random Forest<br/>gana el de mayor AUC"]
    E --> G["Merma: Ridge vs Random Forest<br/>gana el de menor error"]
    F --> H["SHAP → 3 razones en español"]
    F --> I["Semáforo<br/>ROJO ≥ 25 % · AMARILLO ≥ 8 %"]
    H --> J[("prediccion")]
    I --> J
    G --> J
    D --> K[("alerta")]
    I -->|ROJO| K
    F --> L[("modelo_version<br/>métricas de negocio")]
```

| Pieza | Archivo | Detalle |
|---|---|---|
| Variables | `ml/features.py` | Si el pallet aún no entra al túnel, `min_a_tunel` cuenta lo que lleva esperando |
| Reglas de datos no confiables | `ml/anomalias.py` | Valor < -3 °C o > 40 °C; 6 lecturas iguales seguidas; 3 h o más sin dato |
| Isolation Forest | `ml/anomalias.py` | Mira el comportamiento de la señal (saltos, repeticiones), no el nivel de temperatura |
| Umbrales del semáforo | `ml/modelo.py` (`UMBRAL_ROJO`, `UMBRAL_AMARILLO`) | Fijados a mano para la demo |
| Frases de las razones | `ml/modelo.py → frase()` | Traduce cada variable a una oración simple |
| Métricas de negocio | `ml/modelo.py → _metricas_negocio()` | "De cada 10 rechazados avisó de X", falsas alarmas por 100, error medio de merma |

---

## 9. API

Base: `http://localhost:8000` (o `http://localhost:3000/api` a través de nginx). Documentación interactiva: **http://localhost:8000/docs**.

| Método | Ruta | Quién | Para qué |
|---|---|---|---|
| POST | `/login` | todos | Devuelve el token JWT (dura 8 h) |
| GET | `/panel` | todos | Indicadores, gráfico por fundo y "¿dónde se pierde la fruta?" |
| GET | `/lotes` | todos | Pallets ordenados por riesgo. Filtros: `fundo`, `semaforo`, `etapa`, `fecha_desde`, `fecha_hasta`, `q`, `page`, `size` |
| GET | `/lotes/{id}` | todos | Detalle de un lote o de una caja (hereda de su pallet) |
| GET | `/etapas` | todos | Cuántos lotes hay en cada etapa (`fundo` opcional) |
| GET | `/etapas/{etapa}/lotes` | todos | Lotes que están hoy en esa etapa |
| GET | `/mapa` | todos | Resumen por fundo para el mapa del Perú |
| GET | `/alertas` | todos | Bandeja. Filtros: `estado` (ABIERTA, CONFIRMADA, DESCARTADA, TODAS), `tipo` (DATO, RIESGO_ALTO), `fundo` |
| POST | `/alertas/{id}/decision` | **solo calidad** | `{"decision": "CONFIRMA" o "DESCARTA", "comentario": "..."}` |
| GET | `/modelo/metricas` | todos | Métricas del último entrenamiento |
| POST | `/modelo/recalcular` | **solo gerencia** | Reentrena y recalcula todo |

Los permisos se controlan en `api/main.py` con `requiere("calidad")` o `requiere("gerencia")`. Otro rol recibe **403**.

---

## 10. Web: páginas y roles

| Página | Archivo | gerencia | calidad | planta |
|---|---|:---:|:---:|:---:|
| Panel | `pages/Panel.tsx` | ✓ (inicio) | | |
| Lotes | `pages/Lotes.tsx` | ✓ | ✓ | ✓ (inicio) |
| Detalle del lote | `pages/Detalle.tsx` | ✓ | ✓ decide | ✓ |
| Alertas | `pages/Alertas.tsx` | ✓ | ✓ decide (inicio) | ✓ |
| Etapas | `pages/MapaEtapas.tsx` | ✓ | ✓ | ✓ |
| Mapa | `pages/MapaPeru.tsx` | ✓ | ✓ | ✓ |
| Sobre el modelo | `pages/Modelo.tsx` | ✓ | ✓ | ✓ |

El menú y la página de inicio por rol están en `web/src/App.tsx`.

---

## 11. Recorrido de una petición

Ejemplo: Calidad confirma la alerta de `DEMO-SENSOR`.

```mermaid
sequenceDiagram
    actor U as Calidad
    participant W as React (Alertas.tsx)
    participant N as nginx
    participant A as FastAPI (main.py)
    participant D as PostgreSQL
    U->>W: pulsa "Confirmar" y acepta la confirmación
    W->>N: POST /api/alertas/12/decision + token
    N->>A: POST /alertas/12/decision
    A->>A: valida token y rol = calidad (si no, 403)
    A->>D: inserta decision_calidad (usuario, hora, comentario)
    A->>D: alerta.estado = CONFIRMADA
    A-->>W: alerta con su decisión
    W-->>U: "Alerta confirmada" y lista actualizada
```

---

## 12. Cómo cambiar cosas (recetas)

| Quiero… | Edite | Luego |
|---|---|---|
| Cambiar los umbrales del semáforo | `ml/modelo.py` (`UMBRAL_ROJO`, `UMBRAL_AMARILLO`) | `docker compose up -d --build` y **Recalcular** |
| Cambiar cómo se generan los datos | `data/sintetico.py` | `docker compose down -v && docker compose up -d --build` |
| Agregar un caso DEMO | `CASOS_DEMO` en `data/sintetico.py` | Igual que arriba |
| Cambiar una frase de las razones | `frase()` en `ml/modelo.py` | Rebuild y **Recalcular** |
| Agregar una columna a una tabla | `api/models.py`, luego regenere `db/schema.sql` (comando abajo) | `docker compose down -v && docker compose up -d --build` |
| Agregar un endpoint | `api/main.py` | `docker compose up -d --build api` |
| Cambiar una pantalla | `web/src/pages/...` | `cd web && npm install && npm run build`, luego `docker compose up -d --build web` |
| Cambiar usuarios o contraseñas | `api/bootstrap.py`: la lista `USUARIOS` y la contraseña `"demo123"` dentro de `preparar()` | `docker compose down -v && docker compose up -d --build` |

Regenerar `db/schema.sql` después de cambiar `api/models.py`:

```bash
docker compose build api
docker compose run --rm --no-deps -T api python -c "from sqlalchemy.schema import CreateTable, CreateIndex; from sqlalchemy.dialects import postgresql; from api.models import Base; [print(str(CreateTable(t).compile(dialect=postgresql.dialect())).strip()+';\n'+''.join(str(CreateIndex(i).compile(dialect=postgresql.dialect())).strip()+';\n' for i in t.indexes)) for t in Base.metadata.sorted_tables]" > db/schema.sql
```

Desarrollo de la web con recarga automática (necesita Node.js 18+ y la API encendida):

```bash
cd web
npm install
npm run dev
```

> **Importante:** Docker sirve `web/dist`, no `web/src`. Si cambia la web y no ejecuta `npm run build`, Docker seguirá mostrando la versión anterior. Suba también `web/dist` al repositorio.

---

## 13. Pruebas

```bash
docker compose run --rm api pytest -q api/tests
```

Usan su propia base SQLite temporal (no tocan la de la demo). Son 5:

| Prueba | Qué comprueba |
|---|---|
| `test_casos_demo_dan_el_resultado_esperado` | Los 4 casos DEMO dan VERDE, ROJO, ROJO y dato no confiable |
| `test_pallet_hereda_su_estado_a_las_cajas` | Las cajas tienen el semáforo de su pallet |
| `test_planta_no_puede_decidir_alertas` | `planta` recibe 403, `calidad` sí puede y no existe "liberar" |
| `test_trazabilidad_etapas_origen_y_destino` | Cada etapa aparece una vez; etapa actual, origen y destino correctos |
| `test_donde_se_pierde_la_fruta_y_bandeja_de_alertas` | Merma por etapa y bandeja con decisiones |

---

## 14. Problemas frecuentes

| Síntoma | Causa probable | Solución |
|---|---|---|
| `docker: unknown command: docker compose` | Falta el plugin Compose | Linux: `sudo apt install docker-compose-v2`. Windows: Docker Desktop ya lo trae |
| `permission denied ... docker.sock` | El usuario no está en el grupo docker (Linux) | `sudo usermod -aG docker $USER` y volver a iniciar sesión |
| `port is already allocated` | Otro programa usa 3000, 8000 o 5432 | Cerrar ese programa, o cambiar el puerto izquierdo en `docker-compose.yml` (p. ej. `"5433:5432"`) |
| `Read timed out` al construir | Internet lento | Volver a ejecutar `docker compose up --build`; retoma lo ya descargado |
| La API repite "Esperando la base de datos…" | Contenedores viejos con red rota | `docker compose down && docker compose up -d` |
| La web dice "Error 500" justo al encender | La API aún está entrenando | Esperar a `Uvicorn running` y recargar |
| No veo mis cambios de la web | Docker usa `web/dist` | `cd web && npm run build` y `docker compose up -d --build web` |
| Cambié `models.py` y la API falla | La base tiene el esquema viejo | Regenerar `db/schema.sql` y `docker compose down -v && docker compose up -d --build` |

---

## 15. Glosario

| Término | Significado |
|---|---|
| **AC-06** | Componente de aplicación "Motor de riesgo del lote" (este sistema) |
| **AS-06** | Servicio de aplicación de solo consulta que expone el riesgo |
| **DO-01 / 02 / 03 / 05 / 08** | Objetos de datos: Lote, EventoLote, Genealogía, LecturaTemperatura, Excepción |
| **PR-06** | Principio: solo Calidad libera el lote |
| **E1–E7** | Etapas: cosecha, recepción, selección, calidad, empaque, prefrío/cámara, despacho |
| **Corte a túnel** | Minutos desde la cosecha hasta que el pallet entra al túnel de prefrío (meta ≤ 45) |
| **Pulpa** | Temperatura interna de la fruta (objetivo -0,5 °C a 0,5 °C) |
| **Merma** | % de peso que se pierde |
| **MERGE / SPLIT** | Unir lotes (2 cosechas → 1 proceso) / dividir un lote (1 proceso → 2 pallets) |
| **SHAP** | Método que explica cuánto aportó cada variable a la predicción de un lote |
| **Isolation Forest** | Algoritmo que detecta casos que se comportan distinto al resto |
| **AUC** | Medida de qué tan bien el modelo ordena lotes de más a menos riesgo (1 = perfecto, 0,5 = azar) |
| **JWT** | Token firmado que identifica al usuario después del login |
