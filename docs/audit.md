# Baseline audit

The supplied local Python modules and map/cost/Nav2 configuration are now included. The original Nav2 launch license is retained. Cost values and geometric algorithms are preserved. English labels and interfaces are a breaking migration for external consumers. Spanish input aliases are retained deliberately.

## Remaining issues

- The original map contains spatial_relation references to `inicio`, which is not an existing room. Translated to `start`, but not repaired without confirmation. Explicit door connections are valid. The object ID suggests a plant while its class is table; both meanings are preserved.
- The slow preference raises traversal cost to 130; this is not a speed limit. Avoid uses 254.
- Memory is in RAM; the prompt does not include prior plans or history.
- Logger correlation by destination name can misattribute repeated visits. Delayed enqueue may produce premature snapshots.
- Goal preemption, cancellation, stale callbacks and retry timers require fixes before physical deployment.
- Synchronous Ollama requests and unbounded action-server waits may block the node.
- Costmap synchronization uses a fixed delay. Initial timer may overwrite an early overlay. Origin quaternion and matrix dimensions need integration verification.
- Simulator has no velocity watchdog and publishes a dummy scan. Simulation only.
- Nav2 version, TF chain, full bringup, actual speed topics, RViz configuration and physical robot integration remain unverified. No ROS runtime tests were performed.
- Replanning is retry/give_up only. No scientific benchmark or real navigation results are claimed.
