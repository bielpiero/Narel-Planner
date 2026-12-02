# NAREL-Planner — IROS research prototype

Incremental semantic task planning from natural language and a semantic-geometric map. The new core has no ROS 2 dependency. The legacy ROS 2/Nav2 implementation is preserved in `narel_planner/ros/`, `simulation/`, and `launch/`; it does not yet consume the new plan interface. See `docs/legacy_ros_readme.md` and `docs/audit.md` for the legacy baseline.

## Setup

Python 3.10+; from the repository root:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m compileall -q narel_planner launch scripts
```

## Interactive planning

```bash
ollama pull phi3
python -m narel_planner.cli --model phi3 --initial-room kitchen --memory results/logs/session.json
```

Ollama must be running. Use commands such as `Go to the living room avoiding the left corridor`, `Then return to the kitchen`, and `Cancel all goals`. `/quit` exits. `/json {"operations":[{"op":"append","targets":["living room"]}]}` bypasses Ollama and exercises the deterministic planner. `/feedback goal_reached A000001` injects an abstract execution event (use the actual active ID). `/feedback goal_failed A000001` pauses the plan. Recovery from disk pauses outstanding goals; explicitly resume them. Delete or change the memory filename to start a new session. Single writer only.

## Benchmark

```bash
python -m narel_planner.experiments.benchmark_runner --backend replay --output results/replay_new
python -m narel_planner.experiments.benchmark_runner --backend ollama --model phi3 --repetitions 3 --output results/phi3_run1
python -m scripts.generate_figures --run results/phi3_run1 --output results/images/phi3_run1
```

Output directories must not already exist. The supplied 18 scenarios and 35 transitions are a development fixture for the original four-room map, not a held-out scientific dataset. The oracle replay feeds reference operations directly into the planner and does not measure language understanding. Ollama mode compares four prompt contexts (`stateless`, `execution`, `textual`, `structured`) with identical deterministic validation; they are context ablations, not independent planning algorithms. No real Ollama results are supplied. Repetitions with the default seed and temperature are not independent linguistic samples. Add held-out paraphrases, maps, models and seeds for the paper. Each run stores per-step CSV, JSONL state traces and a JSON summary. Exact match checks only fields specified in the scenario expectations. Preservation scores refer to explicitly listed reference action IDs. Latency is end-to-end software time including persistence, not navigation latency.

## Output contract

`PlanManager.apply()` returns `decision` (`accept`, `reject`, `clarify`), optional `reason`, and the current plan. A plan includes revision, active/pending actions, generated `goal_pose` (`x`, `y`, `yaw` in radians, `frame_id`), topological routes, spatial constraints and preferences. Actions have stable IDs within a session. The virtual executor never sends commands to hardware. The current room is an abstract observed state initialized explicitly and updated by injected completion events. A future adapter must bind the action lifecycle to actual execution, transform goal coordinates and enforce constraints in the navigation layer.

## Limitations

- Supports axis-aligned rectangular rooms and objects, a circular robot footprint, bidirectional explicit connections and sampled candidate goals. Free-pose validity and door-width graph connectivity do not prove continuous-space reachability. Door geometry and obstacle passage must be verified by a metric planner.
- Soft preferences favor regions in a graph search; they do not enforce speed limits. Excluding the current room is rejected; egress policy is deferred.
- Map changes require a new session or explicit migration; stored state is bound to the exact map and geometry. No live map update handling yet. The original map retains legacy `spatial_relation` metadata; the graph uses explicit connections.
- Failure feedback pauses and preserves the action; explicit resume retries it. No actual navigation, physical safety, or asynchronous ROS cancellation has been validated. Action IDs do not identify individual asynchronous dispatch attempts; a future adapter needs dispatch IDs.
- The full prompt/LLM integration, language-model accuracy, new maps, multilingual variants, and scientific baselines remain to be evaluated. The old ROS implementation is not upgraded by this release.
