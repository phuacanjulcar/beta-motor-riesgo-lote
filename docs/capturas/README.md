# Capturas del recorrido de demo

Generadas con Chromium headless (Playwright) contra `http://localhost:3000`, con los datos sintéticos y el archivo de ejemplo. Recorrido completo: 21 pasos, 21 correctos, sin errores de consola ni de red. Las cabeceras fijas se muestran como parte de la página para que la captura sea completa.

| Captura | Qué muestra |
|---|---|
| [01-panel.png](01-panel.png) | Panel de gerencia (gerencia): aviso de datos sintéticos, merma «estimado [DE]» |
| [02-lotes-demo-ok.png](02-lotes-demo-ok.png) | DEMO-OK, semáforo VERDE |
| [03-demo-espera.png](03-demo-espera.png) | DEMO-ESPERA, ROJO por espera |
| [04-demo-frio.png](04-demo-frio.png) | DEMO-FRIO, ROJO por pulpa |
| [05-demo-sensor.png](05-demo-sensor.png) | DEMO-SENSOR, dato no confiable |
| [06-etapas.png](06-etapas.png) | Mapa de etapas |
| [07-mapa.png](07-mapa.png) | Mapa de origen |
| [08-modelo.png](08-modelo.png) | Sobre el modelo (AI-M02 método estadístico robusto) |
| [09-calidad-del-dato.png](09-calidad-del-dato.png) | Calidad del dato: DQ-01…DQ-07 y GR-07 |
| [10-estado-calidad.png](10-estado-calidad.png) | Estado de Calidad efectivo con HOLD heredado |
| [11-lotes-codigo-local.png](11-lotes-codigo-local.png) | Lotes: búsqueda por código local; lote importado «sin estimar» |
| [12-brechas.png](12-brechas.png) | Brechas: las 19 GAP con estado e indicador |
| [13-merma-rechazo.png](13-merma-rechazo.png) | Merma y rechazo: fórmula única, M1–M4 (A-06), por fundo |
| [14-cadena-de-frio-gerencia.png](14-cadena-de-frio-gerencia.png) | Cadena de frío (gerencia) |
| [15-correspondencias-403-redirige.png](15-correspondencias-403-redirige.png) | Gerencia no ve Correspondencias (redirige) |
| [16-alertas-calidad.png](16-alertas-calidad.png) | Alertas (calidad) |
| [17-importar.png](17-importar.png) | Importar el ejemplo (data steward) |
| [18-cadena-de-frio-ds.png](18-cadena-de-frio-ds.png) | Cadena de frío CAM-OLM-01: AI-M02, regla de umbral, anticipo |
| [19-correspondencias.png](19-correspondencias.png) | Correspondencias: sugerencias de AI-M03 y un código sin candidato confiable |
| [20-aprobar-y-buscar.png](20-aprobar-y-buscar.png) | Tras aprobar #1, Lotes encuentra el lote por la ReferenciaLocal |
| [21-cerrar-alerta-frio.png](21-cerrar-alerta-frio.png) | Cierre de la alerta de frío por planta (STK-03) |
