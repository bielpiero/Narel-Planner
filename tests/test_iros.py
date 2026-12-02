import copy
import json
from pathlib import Path
import pytest
from narel_planner.core.plan_manager import PlanManager
from narel_planner.environment.goal_generator import generate_goal, valid_goal
from narel_planner.environment.topological_graph import SemanticEnvironment
from narel_planner.execution.virtual_executor import VirtualExecutor
from narel_planner.llm.prompt_builder import build_prompt
from narel_planner.memory.persistent_memory import PersistentMemory
from narel_planner.paths import config_dir
from narel_planner.experiments.benchmark_runner import run


@pytest.fixture
def data():
    return json.loads((config_dir() / 'maps/simple_map.json').read_text())


def apply(manager, *ops):
    return manager.apply({'operations': list(ops)})


def test_automatic_goal_avoids_furniture(data):
    room = copy.deepcopy(data['rooms'][-1])
    room['objects'][0].update(position_x=5, position_y=8.5)
    goal = generate_goal(room, 0.3, 0.1)
    assert (goal['x'], goal['y']) != (5, 8.5)
    assert valid_goal(room, goal['x'], goal['y'], 0.3)


def test_no_free_goal(data):
    room = copy.deepcopy(data['rooms'][0])
    room.update(width=0.4)
    with pytest.raises(ValueError):
        generate_goal(room, 0.3, 0.1)


def test_route_and_preference(data):
    env = SemanticEnvironment(data)
    assert env.route('kitchen', 'living room', ['left corridor']) == ['kitchen', 'right corridor', 'living room']
    assert env.route('kitchen', 'living room', prefer=['right corridor']) == ['kitchen', 'right corridor', 'living room']
    assert env.route('kitchen', 'living room', ['left corridor', 'right corridor']) is None


def test_narrow_door(data):
    data['connections'][0]['width'] = 0.4
    env = SemanticEnvironment(data)
    assert 'left corridor' not in env.edges['kitchen']


def test_atomic_reject(data):
    planner = PlanManager(data, 'kitchen')
    apply(planner, {'op': 'append', 'targets': ['living room']})
    before = planner.state.to_dict()
    result = apply(planner, {'op': 'cancel'}, {'op': 'append', 'targets': ['garage']})
    assert result['decision'] == 'reject'
    assert planner.state.to_dict() == before


def test_duplicate_destination_identity(data):
    planner = PlanManager(data, 'kitchen')
    apply(planner, {'op': 'append', 'targets': ['living room', 'living room']})
    a, b = planner.state.actions
    assert a.action_id != b.action_id
    apply(planner, {'op': 'remove', 'action_id': b.action_id})
    assert [action.action_id for action in planner.state.actions] == [a.action_id]


def test_recovery(data, tmp_path):
    store = PersistentMemory(tmp_path / 'state.json')
    planner = PlanManager(data, 'kitchen', store)
    apply(planner, {'op': 'append', 'targets': ['living room']}, {'op': 'add_constraint', 'target': 'left corridor'})
    recovered = PlanManager(data, 'kitchen', store)
    assert recovered.state.actions == planner.state.actions
    assert recovered.state.avoid == planner.state.avoid
    assert recovered.state.paused
    assert VirtualExecutor(recovered).dispatch() is None


def test_changed_map_refused(data, tmp_path):
    store = PersistentMemory(tmp_path / 'state.json')
    planner = PlanManager(data, 'kitchen', store)
    apply(planner, {'op': 'append', 'targets': ['living room']})
    data['rooms'][0]['width'] += 1
    with pytest.raises(ValueError, match='different environment'):
        PlanManager(data, 'kitchen', store)


def test_feedback(data):
    planner = PlanManager(data, 'kitchen')
    apply(planner, {'op': 'append', 'targets': ['living room', 'kitchen']})
    executor = VirtualExecutor(planner)
    action_id = executor.dispatch()['action_id']
    assert executor.inject('goal_reached', 'unknown')['decision'] == 'reject'
    assert executor.inject('goal_failed', action_id)['decision'] == 'accept'
    assert executor.dispatch() is None
    apply(planner, {'op': 'resume'})
    assert executor.inject('goal_reached', action_id)['decision'] == 'accept'
    assert executor.inject('goal_reached', action_id)['decision'] == 'reject'
    assert planner.state.current_room == 'living room'


def test_context_modes(data):
    planner = PlanManager(data, 'kitchen')
    planner.apply({'operations': [{'op': 'append', 'targets': ['living room']}]}, 'A unique prior instruction')
    assert 'A000001' not in build_prompt('Continue', planner.state, planner.environment, 'stateless')
    assert 'A000001' in build_prompt('Continue', planner.state, planner.environment, 'execution')
    assert 'A unique prior instruction' not in build_prompt('Continue', planner.state, planner.environment, 'execution')
    assert 'A unique prior instruction' in build_prompt('Continue', planner.state, planner.environment, 'textual')
    assert 'A unique prior instruction' in build_prompt('Continue', planner.state, planner.environment, 'structured')


@pytest.mark.parametrize('operation', [{'op': 'invent'}, {'op': 'append', 'targets': 'living room'}, {'op': 'remove', 'action_id': 'bad'}, {'op': 'cancel', 'extra': 1}])
def test_bad_operations(data, operation):
    planner = PlanManager(data, 'kitchen')
    assert apply(planner, operation)['decision'] == 'reject'
    assert planner.state.revision == 0


def test_benchmark(data, tmp_path):
    scenarios = json.loads((Path(__file__).resolve().parents[1] / 'benchmarks/scenarios.json').read_text())
    result = run(scenarios, data, tmp_path / 'run', ['oracle_replay'], 1)
    assert result[0]['exact_match'] == 1
    assert result[0]['steps'] == 35
