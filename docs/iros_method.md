# IROS scope and implementation notes

## Research scope

Given a semantic-geometric environment, current region and sequence of natural-language instructions, generate and maintain a structured semantic action plan. The language model proposes operations; deterministic code validates and commits the candidate state. Metric navigation, control and actuation are out of scope. Candidate poses are derived from geometry rather than manually assigned waypoints.

## State and transitions

State contains the current room, ordered outstanding actions with stable IDs, constraints, preferences, pause state, completed IDs, accepted interaction history and revision. Operations: append, prepend, insert_before, replace_all, replace, remove, cancel, pause, resume, add_constraint, remove_constraint, add_preference, remove_preference, clarify. All edits in one command are atomic: invalid edits leave the previous plan unchanged. A clarification is a non-mutating response. Persistence uses atomic file replacement and a map fingerprint. Only accepted transitions and restarts are stored in cognitive history; benchmark traces also record rejected proposals.

The graph uses explicitly connected rooms and minimum passage width based on robot diameter plus clearance. Dijkstra search minimizes a simple positive edge cost (1 into preferred regions, 2 otherwise); avoided regions are excluded. The candidate goal is the room center when valid, otherwise the nearest valid center-aligned sample. Validity checks wall clearance and rectangular non-navigable objects. This is not a continuous-path or collision-avoidance guarantee. The goal orientation is a fixed zero-radian default.

## Experiment status

Included: development benchmark with 18 scenarios and 35 transitions, deterministic replay, four context modes for real inference, JSONL traces, CSV metrics, figure generator, and unit tests. Replay uses known operations and is a software regression check, not an estimate of language-model accuracy or a scientific comparison.

Before submission: freeze independent ground truth; add 3/5/8-room maps and held-out instructions; quantify language-model performance, geometric validity, topological feasibility, constraint compliance and preservation; record model versions, inference settings and hardware; compare against the original planner and suitable published methods; verify interoperability with Mapper; include failure cases. Reserve actual navigation, live map updates and physical trials for the journal extension unless needed for conference evidence.
