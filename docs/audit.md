# Auditoría de la baseline

## Cambios realizados

- Eliminación de comentarios explicativos y de parches, conservando el aviso de licencia del launch.
- Reorganización por responsabilidad, imports absolutos, rutas comunes y separación del logger independiente de ROS.
- Seis tests unitarios nuevos, sin alterar los algoritmos originales.

## Hallazgos pendientes (no corregidos en esta baseline)

1. Falta cost_module.py y los JSON/YAML originales. Sin ellos no se verifica la geometría, costes ni comportamiento Nav2.
2. El historial, restricciones y preferencias viven en RAM; no hay recuperación de memoria tras reiniciar. El prompt no incorpora el historial ni el SAP previo.
3. El logger correlaciona por nombre de habitación y diff_saps indexa por destino; las visitas repetidas pueden quedar mal contabilizadas. La primera ventana de historial se descarta. La foto posterior al comando puede preceder al envío retrasado del SAP y cerrar una interacción como no_execution incorrectamente.
4. El ejecutor descarta referencias al objetivo anterior y depende de preemption; no cancela explícitamente y la respuesta tardía de aceptación puede asociarse a una acción equivocada. Una orden de cancelación sin destino no llega al enqueue. Revisar también el temporizador de reintentos al sustituir planes.
5. Ollama usa HTTP síncrono (timeout 120 s) y el cliente de Nav2 espera sin límite al servidor; pueden bloquear el nodo. Los errores LLM se convierten en directivas vacías.
6. La validación de destinos comprueba si se mencionó alguna habitación, no si cada destino fue mencionado. No hay resolución contextual de referencias ni diálogo bidireccional.
7. La sincronización del costmap es una espera fija, no una confirmación. El timer inicial del nodo de costes puede publicar el mapa base después de un overlay recibido temprano. Revisar QoS, dimensión real de la matriz y quaternion de origen (no inicializado a identidad explícitamente).
8. Una preferencia slow se traduce a overlay de costes, pero no puede demostrarse reducción física de velocidad sin revisar cost_module y YAML.
9. El simulador integra la última velocidad sin watchdog y genera escaneo ficticio; no valida seguridad en robot físico ni sustituye sensores reales.
10. La política de replanning es retry/give_up, no una regeneración semántica del plan. No hay benchmark, baselines, ground truth ni scripts de análisis aportados.

## Siguiente fase

Recuperar dependencias originales; validar arranque y navegación; corregir correlación y cancelaciones con tests; desacoplar núcleo, memoria, cliente Ollama y transporte ROS; después diseñar ablations y benchmark reproducible para IROS y revista. No presentar los tests unitarios como resultados experimentales del artículo.
