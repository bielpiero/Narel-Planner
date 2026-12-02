from narel_planner.core.semantic_grounding import ground
from narel_planner.core.semantic_action_plan import build_sap, ActionStatus
from narel_planner.core.execution_feedback import ExecutionFeedbackManager, FailureReason
from narel_planner.core.replanning import ReplanningPolicy, ReplanningDecision
from narel_planner.experiments.planner_logger import diff_saps, extract_new_hk_entries, PlannerLogger
from narel_planner.environment.read_environment_json import load_environment_json


def test_grounding():
    plan, unknown = ground({"destinations": ["Kitchen", "missing"], "constraints": ["hall"], "preferences": ["hall"]}, {"kitchen": (0, 0, 0), "hall": (1, 0, 0)})
    assert [a.target for a in plan.actions] == ["kitchen"]
    assert plan.actions[0].status == ActionStatus.PENDING
    assert unknown["destinations"] == ["missing"]
    assert plan.constraints[0].target == plan.preferences[0].target == "hall"


def test_replanning():
    action = build_sap(["hall"])[0]
    manager = ExecutionFeedbackManager()
    outcome = manager.record_failure(action, FailureReason.NOT_REACHED)
    policy = ReplanningPolicy()
    assert policy.decide(outcome) == ReplanningDecision.RETRY
    action.retry_count = 2
    assert policy.decide(outcome) == ReplanningDecision.GIVE_UP
    assert manager.record_success(action).succeeded


def test_sap_diff():
    before = [{"target": "a", "status": "pending"}]
    after = [{"target": "a", "status": "in_progress"}, {"target": "b"}]
    assert diff_saps(before, after) == ([after[1]], [], [after[0]])


def test_history_overlap():
    assert extract_new_hk_entries(["a", "b"], ["b", "c"]) == ["c"]


def test_environment(tmp_path):
    path = tmp_path / "map.json"
    path.write_text('{"rooms": []}')
    assert load_environment_json(path) == {"rooms": []}


def test_logger(tmp_path):
    logger = PlannerLogger(tmp_path)
    logger.on_planning_event({"interaction_id": 1, "sap_before": [], "sap_after": []})
    assert (tmp_path / "planner_log.csv").is_file()
    assert len(list(tmp_path.glob("*.json"))) == 1
