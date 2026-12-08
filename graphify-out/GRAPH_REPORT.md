# Graph Report - demorandano  (2026-12-08)

## Corpus Check
- 42 files · ~19,982 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 8 file(s) not represented in the graph (top: (none) 6, .example 1, .conf 1)

## Summary
- 376 nodes · 781 edges · 18 communities (10 shown, 8 thin omitted)
- Extraction: 92% EXTRACTED · 8% INFERRED · 0% AMBIGUOUS · INFERRED: 63 edges (avg confidence: 0.95)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- main.py
- package.json
- db
- modelo.py
- Guía del proyecto: Motor de riesgo del lote (AC-06)
- Detalle.tsx
- anomalias.py
- CLAUDE.md
- conftest.py
- compilerOptions
- Arquitectura de la demo
- schema.sql

## God Nodes (most connected - your core abstractions)
1. `api()` - 25 edges
2. `recalcular()` - 21 edges
3. `lote_detalle()` - 20 edges
4. `Lote` - 18 edges
5. `Guía del proyecto: Motor de riesgo del lote (AC-06)` - 16 edges
6. `Base` - 15 edges
7. `Detalle()` - 15 edges
8. `pct()` - 15 edges
9. `Prediccion` - 13 edges
10. `preparar()` - 13 edges

## Surprising Connections (you probably didn't know these)
- `Mapa visual del código (Graphify)` --references--> `api()`  [INFERRED]
  docs/GUIA_DEL_PROYECTO.md → web/src/api.ts
- `Mapa visual del código (Graphify)` --references--> `lote_detalle()`  [INFERRED]
  docs/GUIA_DEL_PROYECTO.md → api/main.py
- `Mapa visual del código (Graphify)` --references--> `Lote`  [INFERRED]
  docs/GUIA_DEL_PROYECTO.md → api/models.py
- `12. Cómo cambiar cosas (recetas)` --references--> `preparar()`  [INFERRED]
  docs/GUIA_DEL_PROYECTO.md → api/bootstrap.py
- `12. Cómo cambiar cosas (recetas)` --references--> `frase()`  [INFERRED]
  docs/GUIA_DEL_PROYECTO.md → ml/modelo.py

## Import Cycles
- None detected.

## Communities (18 total, 8 thin omitted)

### Community 0 - "main.py"
Cohesion: 0.10
Nodes (29): _alerta(), decidir(), DecisionIn, etapa_lotes(), _etapas(), etapas_resumen(), listar_alertas(), login() (+21 more)

### Community 1 - "package.json"
Cohesion: 0.08
Nodes (31): autoprefixer, postcss, react-dom, tailwindcss, @types/react, @types/react-dom, typescript, vite (+23 more)

### Community 2 - "db"
Cohesion: 0.06
Nodes (31): build, depends_on, environment, ports, context, dockerfile, condition, environment (+23 more)

### Community 3 - "modelo.py"
Cohesion: 0.07
Nodes (27): esperar_bd(), hash_password(), preparar(), verificar_password(), get_session(), Base, Caja, Contenedor (+19 more)

### Community 4 - "Guía del proyecto: Motor de riesgo del lote (AC-06)"
Cohesion: 0.07
Nodes (25): 10. Web: páginas y roles, 11. Recorrido de una petición, 14. Problemas frecuentes, 15. Glosario, 1. Arranque en 3 minutos, 2. Qué hace el sistema, 3. Mapa general, 4. Mapa de carpetas y archivos (+17 more)

### Community 5 - "Detalle.tsx"
Cohesion: 0.06
Nodes (74): react, react-router-dom, recharts, api(), fecha(), guardarSesion(), leerSesion(), pct() (+66 more)

### Community 8 - "conftest.py"
Cohesion: 0.23
Nodes (8): client(), token(), test_casos_demo_dan_el_resultado_esperado(), test_donde_se_pierde_la_fruta_y_bandeja_de_alertas(), test_pallet_hereda_su_estado_a_las_cajas(), test_planta_no_puede_decidir_alertas(), test_trazabilidad_etapas_origen_y_destino(), 13. Pruebas

### Community 10 - "compilerOptions"
Cohesion: 0.17
Nodes (11): compilerOptions, isolatedModules, jsx, lib, module, moduleResolution, noEmit, skipLibCheck (+3 more)

### Community 14 - "Arquitectura de la demo"
Cohesion: 0.33
Nodes (5): Arquitectura de la demo, Flujo, Objetos de datos usados, Proceso del lote, Ubicación en la arquitectura

### Community 16 - "schema.sql"
Cohesion: 0.15
Nodes (25): alerta, caja, contenedor, decision_calidad, evento_lote, genealogia_lote, ix_alerta_estado, ix_alerta_lot_id (+17 more)

## Knowledge Gaps
- **8 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `api()` connect `Detalle.tsx` to `main.py`?**
  _High betweenness centrality (0.308) - this node is a cross-community bridge._
- **Are the 4 inferred relationships involving `recalcular()` (e.g. with `Alerta` and `DecisionCalidad`) actually correct?**
  _`recalcular()` has 4 INFERRED edges - model-reasoned connections that need verification._
- **Should `main.py` be split into smaller, more focused modules?**
  _Cohesion score 0.09725490196078432 - nodes in this community are weakly interconnected._
- **Why does `Mapa visual del código (Graphify)` connect `main.py` to `Guía del proyecto: Motor de riesgo del lote (AC-06)`, `Detalle.tsx`?**
  _High betweenness centrality (0.307) - this node is a cross-community bridge._
- **Are the 10 inferred relationships involving `lote_detalle()` (e.g. with `Alerta` and `Caja`) actually correct?**
  _`lote_detalle()` has 10 INFERRED edges - model-reasoned connections that need verification._
- **Should `package.json` be split into smaller, more focused modules?**
  _Cohesion score 0.07954545454545454 - nodes in this community are weakly interconnected._
- **Why does `Lote` connect `main.py` to `modelo.py`?**
  _High betweenness centrality (0.148) - this node is a cross-community bridge._