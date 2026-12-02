# NAREL-Planner

Semantic navigation baseline with ROS 2, Nav2 and Ollama. Source identifiers, prompts, messages, configuration keys and example map labels use English. Spanish command phrases remain as input aliases, not as interface identifiers.

## Install and test

From the repository root, using Python 3.10+:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m compileall -q narel_planner launch
```

ROS 2 and Nav2 must be installed separately. This is a source-layout project, not an installed ament package. Use the same Nav2 distribution as the original implementation.

## Configuration

- `config/maps/simple_map.json`: original four-room circuit, translated labels.
- `config/cost_library.json`: original numerical costs, English object categories.
- `config/nav2_params.yaml`: original Nav2 parameters with renamed custom layer and topics.
- `NAREL_CONFIG_DIR`, `NAREL_RESULTS_DIR`: optional path overrides.

## Run (simulation only)

In separate terminals with ROS 2 sourced and the repository root as the working directory:

```bash
ollama pull phi3
ros2 launch "$PWD/launch/navigation_launch.py" params_file:="$PWD/config/nav2_params.yaml"
python -m narel_planner.ros.cost_injection_node
python -m narel_planner.ros.navigation_node
python -m narel_planner.ros.planner_logger_node
python -m narel_planner.simulation.wheelchair_simulator
```

Ollama must be running on localhost:11434. Verify the map-to-odom-to-base_link transform chain and Nav2 velocity topics before sending commands. The dummy scan is for simulation only and must never be used as a physical safety sensor.

```bash
ros2 topic pub --once /user_command std_msgs/msg/String "{data: 'Go to the living room'}"
```

## Interface migration

| Previous | Current |
|---|---|
| /comando_usuario | /user_command |
| /mapa_de_costes | /cost_map |
| /scan_fantasma | /dummy_scan |
| /solicitud_aclaracion | /clarification_request |
| mapa_semantico | semantic_map |
| restricciones | constraints |
| preferencias | preferences |
| objetivo_activo_Gk | active_goal_Gk |
| pendientes_Pk | pending_actions_Pk |
| historial_Hk | history_Hk |

Update external publishers, subscribers and recorded-data consumers accordingly. Translated prompts may change model behavior; Ollama integration has not been tested.

## Results

Logs go to `results/logs/`; optional cost-map images go to `results/images/`. Tables and experiment scripts have dedicated directories. See `docs/audit.md` for limitations.
