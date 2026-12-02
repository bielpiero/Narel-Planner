import csv
import json
import time
from datetime import datetime
from pathlib import Path

def diff_saps(sap_before, sap_after):
    before_by_target = {a['target']: a for a in sap_before}
    after_by_target = {a['target']: a for a in sap_after}

    added = [a for target, a in after_by_target.items() if target not in before_by_target]
    removed = [a for target, a in before_by_target.items() if target not in after_by_target]
    modified = [
        a for target, a in after_by_target.items()
        if target in before_by_target and before_by_target[target] != a
    ]
    return added, removed, modified

def extract_new_hk_entries(previous_tail, new_tail):
    if not previous_tail:
        return []

    max_overlap = min(len(previous_tail), len(new_tail))
    for overlap in range(max_overlap, 0, -1):
        if previous_tail[-overlap:] == new_tail[:overlap]:
            return new_tail[overlap:]

    return new_tail

def parse_hk_success(entry):
    prefix = "completado -> "
    if entry.startswith(prefix):
        return entry[len(prefix):]
    return None

CSV_COLUMNS = [
    "interaction_id", "timestamp_request", "timestamp_resolved", "user_command",
    "discard_mode", "removal_mode",
    "llm_destinations", "llm_constraints", "llm_preferences",
    "planning_latency_seconds",
    "cognitive_state_before", "cognitive_state_after",
    "sap_before", "sap_after",
    "actions_added", "actions_removed", "actions_modified",
    "active_constraints_snapshot",
    "outcomes", "execution_result_summary", "total_replanning_latency_seconds",
]

class PlannerLogger:
    def __init__(self, output_dir, scenario_name="run", csv_filename="planner_log.csv",
                 timeout_seconds=300.0, now_fn=time.time):
        self.output_dir = Path(output_dir)
        self.scenario_name = scenario_name
        self.csv_filename = csv_filename
        self.timeout_seconds = timeout_seconds
        self._now = now_fn

        self.open_interactions = {}
        self.target_fifo = []
        self._last_hk_tail = []
        self._last_retry_count_seen = {}
        self.last_active_constraints = {"restricciones": [], "preferencias": []}

    def on_planning_event(self, event):
        interaction_id = event['interaction_id']
        added, removed, modified = diff_saps(event.get('sap_before', []), event.get('sap_after', []))
        added_targets = [a['target'] for a in added]

        record = {
            "interaction_id": interaction_id,
            "timestamp_request": self._now_iso(),
            "timestamp_resolved": None,
            "user_command": event.get('user_command'),
            "discard_mode": event.get('discard_mode'),
            "removal_mode": event.get('removal_mode'),
            "llm_directives": event.get('llm_directives') or {},
            "planning_latency_seconds": event.get('planning_latency_seconds'),
            "cognitive_state_before": event.get('cognitive_state_before'),
            "cognitive_state_after": event.get('cognitive_state_after'),
            "sap_before": event.get('sap_before'),
            "sap_after": event.get('sap_after'),
            "actions_added": added,
            "actions_removed": removed,
            "actions_modified": modified,
            "active_constraints_snapshot": self.last_active_constraints,
            "outcomes": [],
            "pending_targets": list(added_targets),
            "failure_start_times": {},
            "_request_time": self._now(),
        }
        self.open_interactions[interaction_id] = record
        for target in added_targets:
            self.target_fifo.append((target, interaction_id))

        if not added_targets:
            self._finalize_interaction(interaction_id, forced_summary="no_execution")

    def on_cognitive_state(self, state):
        new_tail = state.get('historial_Hk', [])
        new_entries = extract_new_hk_entries(self._last_hk_tail, new_tail)
        self._last_hk_tail = list(new_tail)

        for entry in new_entries:
            target = parse_hk_success(entry)
            if target is not None:
                retry_count = self._last_retry_count_seen.get(target, 0)
                self._resolve_target(target, result="success", reason=None, retry_count=retry_count, decision=None)

    def on_replanning_event(self, event):
        target = event.get('target')
        decision = event.get('decision')
        retry_count = event.get('retry_count', 0)
        reason = event.get('reason')

        record = self._find_open_record_for_target(target)
        if record is not None and target not in record['failure_start_times']:
            record['failure_start_times'][target] = self._now()

        if decision == 'retry':
            self._last_retry_count_seen[target] = retry_count
            return

        if decision == 'give_up':
            self._resolve_target(target, result="failed_after_retries", reason=reason, retry_count=retry_count, decision=decision)

    def on_active_constraints(self, data):
        self.last_active_constraints = data

    def check_timeouts(self):
        now = self._now()
        stale_ids = [
            interaction_id for interaction_id, record in self.open_interactions.items()
            if (now - record['_request_time']) > self.timeout_seconds
        ]
        for interaction_id in stale_ids:

            self.target_fifo = [(t, i) for (t, i) in self.target_fifo if i != interaction_id]
            self._finalize_interaction(interaction_id, forced_summary="timeout")

    def _find_open_record_for_target(self, target):
        for fifo_target, interaction_id in self.target_fifo:
            if fifo_target == target:
                return self.open_interactions.get(interaction_id)
        return None

    def _resolve_target(self, target, result, reason, retry_count, decision):
        match_index = None
        for i, (fifo_target, _interaction_id) in enumerate(self.target_fifo):
            if fifo_target == target:
                match_index = i
                break
        if match_index is None:
            return

        _, interaction_id = self.target_fifo.pop(match_index)
        record = self.open_interactions.get(interaction_id)
        if record is None:
            return

        replanning_latency = None
        failure_start = record['failure_start_times'].pop(target, None)
        if failure_start is not None:
            replanning_latency = self._now() - failure_start

        record['outcomes'].append({
            "target": target,
            "result": result,
            "retry_count": retry_count,
            "reason": reason,
            "decision": decision,
            "replanning_latency_seconds": replanning_latency,
        })

        if target in record['pending_targets']:
            record['pending_targets'].remove(target)

        if not record['pending_targets']:
            self._finalize_interaction(interaction_id)

    def _finalize_interaction(self, interaction_id, forced_summary=None):
        record = self.open_interactions.pop(interaction_id, None)
        if record is None:
            return

        record['timestamp_resolved'] = self._now_iso()

        results = [outcome['result'] for outcome in record['outcomes']]
        if forced_summary is not None:
            summary = forced_summary
        elif not results:
            summary = "no_execution"
        elif all(r == "success" for r in results):
            summary = "success"
        elif all(r != "success" for r in results):
            summary = "failure"
        else:
            summary = "partial_failure"
        record['execution_result_summary'] = summary

        replanning_latencies = [
            outcome['replanning_latency_seconds'] for outcome in record['outcomes']
            if outcome['replanning_latency_seconds'] is not None
        ]
        record['total_replanning_latency_seconds'] = sum(replanning_latencies) if replanning_latencies else None

        self._write_csv_row(record)
        self._write_json_file(record)

    def _write_csv_row(self, record):
        self.output_dir.mkdir(parents=True, exist_ok=True)
        csv_path = self.output_dir / self.csv_filename
        file_exists = csv_path.exists()

        llm_directives = record.get('llm_directives') or {}
        row = {
            "interaction_id": record['interaction_id'],
            "timestamp_request": record['timestamp_request'],
            "timestamp_resolved": record['timestamp_resolved'],
            "user_command": record['user_command'],
            "discard_mode": record['discard_mode'],
            "removal_mode": record['removal_mode'],
            "llm_destinations": json.dumps(llm_directives.get('destinations', []), ensure_ascii=False),
            "llm_constraints": json.dumps(llm_directives.get('constraints', []), ensure_ascii=False),
            "llm_preferences": json.dumps(llm_directives.get('preferences', []), ensure_ascii=False),
            "planning_latency_seconds": record['planning_latency_seconds'],
            "cognitive_state_before": json.dumps(record['cognitive_state_before'], ensure_ascii=False),
            "cognitive_state_after": json.dumps(record['cognitive_state_after'], ensure_ascii=False),
            "sap_before": json.dumps(record['sap_before'], ensure_ascii=False),
            "sap_after": json.dumps(record['sap_after'], ensure_ascii=False),
            "actions_added": len(record['actions_added']),
            "actions_removed": len(record['actions_removed']),
            "actions_modified": len(record['actions_modified']),
            "active_constraints_snapshot": json.dumps(record['active_constraints_snapshot'], ensure_ascii=False),
            "outcomes": json.dumps(record['outcomes'], ensure_ascii=False),
            "execution_result_summary": record['execution_result_summary'],
            "total_replanning_latency_seconds": record['total_replanning_latency_seconds'],
        }

        with open(csv_path, 'a', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
            if not file_exists:
                writer.writeheader()
            writer.writerow(row)

    def _write_json_file(self, record):
        self.output_dir.mkdir(parents=True, exist_ok=True)
        timestamp_for_filename = record['timestamp_request'].replace(':', '').replace('-', '').replace('.', '_')
        filename = f"{self.scenario_name}_{record['interaction_id']}_{timestamp_for_filename}.json"
        json_path = self.output_dir / filename

        serializable = {
            key: value for key, value in record.items()
            if not key.startswith('_') and key not in ('pending_targets', 'failure_start_times')
        }
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(serializable, f, ensure_ascii=False, indent=2)

    def _now_iso(self):
        return datetime.now().isoformat()
