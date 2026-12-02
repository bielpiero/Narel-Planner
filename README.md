# NAREL-Planner

Baseline reorganizada a partir de los 11 archivos originales. No modifica la política de planificación, los prompts, los mensajes ROS ni los algoritmos existentes. Se han separado el logger puro y su adaptador ROS, actualizado imports y centralizado rutas. Se conserva el aviso Apache original del launch de Nav2.

## Instalación y pruebas

Desde la raíz del repositorio, con Python 3.10+:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m compileall -q narel_planner launch
```

ROS 2 y Nav2 se instalan por separado según la distribución utilizada en el robot. Este repositorio todavía no incluye un paquete ament/colcon. Ejecutar desde la raíz con el entorno ROS cargado. No se ha comprobado la compatibilidad con una distribución concreta.

## Archivos originales pendientes

- `cost_module.py`: colocar en `narel_planner/environment/` (debe proporcionar `load_cost_library`, `complex_cost_injection`, `apply_semantic_overlay`).
- `config/costes_preestablecidos.json`
- `config/ejemplo_natalia.json`
- `config/mi_configuracion.yaml`
- Si existen: configuración RViz, árbol de comportamiento personalizado, launch general y scripts de experimentos originales.

No se incluyen sustitutos ficticios. El nodo de costes no puede ejecutarse sin esos archivos. El mapa se comparte entre el nodo semántico y el de costes. `NAREL_CONFIG_DIR` y `NAREL_RESULTS_DIR` permiten cambiar las rutas.

## Ejecución prevista (tras recuperar las dependencias)

En terminales separadas, con ROS 2 cargado y desde la raíz:

```bash
ollama pull phi3
ros2 launch "$PWD/launch/navigation_launch.py" params_file:="$PWD/config/mi_configuracion.yaml"
python -m narel_planner.ros.cost_injection_node
python -m narel_planner.ros.navigation_node
python -m narel_planner.ros.planner_logger_node
python -m narel_planner.simulation.wheelchair_simulator
```

Ollama debe estar sirviendo en localhost:11434. Comprobar la cadena TF map→odom→base_link y los topics definidos por el YAML antes de lanzar comandos. El simulador publica un láser ficticio despejado; nunca usarlo como sensor de seguridad de la silla real.

## Resultados

`results/logs/`: CSV y JSON reales generados por el logger. `results/images/` y `results/tables/`: reservados para análisis experimental posterior. `scripts/`: reservado para herramientas de reproducción y análisis. No hay resultados de navegación generados en esta entrega.

## Validación

Seis pruebas unitarias ejecutadas sin ROS: grounding, política de reintentos, diferencias SAP, historial, lectura de mapas y escritura del logger. No se han ejecutado Ollama, Nav2 ni simulación. Consultar `docs/audit.md`.
