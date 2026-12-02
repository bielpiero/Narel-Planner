import copy
import hashlib
import json
from narel_planner.core.plan_operators import parse_operations
from narel_planner.core.plan_validator import validate_plan
from narel_planner.environment.topological_graph import SemanticEnvironment
from narel_planner.memory.cognitive_state import CognitiveState, PlannedAction


class PlanManager:
    def __init__(self, map_data, initial_room, memory=None, radius=0.25, clearance=0.05, resolution=0.1):
        self.environment = SemanticEnvironment(map_data, radius, clearance, resolution)
        self.signature = hashlib.sha256(json.dumps([map_data, radius, clearance, resolution], sort_keys=True).encode()).hexdigest()
        self.memory = memory
        if memory and memory.path.exists():
            state = memory.load()
            if state.map_signature != self.signature:
                raise ValueError('Stored state belongs to a different environment or geometry')
            validate_plan(state, self.environment)
            state.paused = bool(state.actions) or state.paused
            self.state = state
            self._commit(state, {'event': 'restart'})
        else:
            self.state = CognitiveState(self.environment.resolve(initial_room), map_signature=self.signature)

    def _commit(self, candidate, record):
        candidate.revision += 1
        candidate.history.append(record)
        if self.memory:
            self.memory.save(candidate)
        self.state = candidate

    def _new(self, state, target):
        action = PlannedAction(f'A{state.next_action_id:06d}', self.environment.resolve(target))
        state.next_action_id += 1
        return action

    def apply(self, payload, instruction=''):
        candidate = copy.deepcopy(self.state)
        try:
            operations = parse_operations(payload)
            if operations[0]['op'] == 'clarify':
                return {'decision': 'clarify', 'reason': operations[0]['question'], 'plan': self.state.output()}
            for op in operations:
                self._apply_operation(candidate, op)
            validate_plan(candidate, self.environment)
        except (ValueError, KeyError, TypeError) as error:
            return {'decision': 'reject', 'reason': str(error), 'plan': self.state.output()}
        self._commit(candidate, {'event': 'command', 'instruction': instruction, 'operations': operations})
        return {'decision': 'accept', 'plan': self.state.output()}

    def _apply_operation(self, state, op):
        kind = op['op']
        if kind in ('append', 'prepend', 'replace_all', 'insert_before'):
            actions = [self._new(state, t) for t in op['targets']]
            if kind == 'append':
                state.actions.extend(actions)
            elif kind == 'prepend':
                state.actions[0:0] = actions
            elif kind == 'replace_all':
                state.actions = actions
            else:
                index = self._index(state, op['action_id'])
                state.actions[index:index] = actions
        elif kind in ('replace', 'remove'):
            index = self._index(state, op['action_id'])
            if kind == 'replace':
                state.actions[index] = self._new(state, op['target'])
            else:
                state.actions.pop(index)
        elif kind == 'cancel':
            state.actions.clear()
            state.paused = False
        elif kind == 'pause':
            state.paused = True
        elif kind == 'resume':
            state.paused = False
        else:
            collection = state.avoid if 'constraint' in kind else state.prefer
            target = self.environment.resolve(op['target'])
            if kind.startswith('add') and target not in collection:
                collection.append(target)
            elif kind.startswith('remove') and target in collection:
                collection.remove(target)
            collection.sort()

    @staticmethod
    def _index(state, action_id):
        for index, action in enumerate(state.actions):
            if action.action_id == action_id:
                return index
        raise ValueError(f'Unknown action ID: {action_id}')

    def feedback(self, event, action_id):
        if event not in ('goal_reached', 'goal_failed') or not self.state.actions or self.state.actions[0].action_id != action_id or self.state.paused:
            return {'decision': 'reject', 'reason': 'Unexpected or stale feedback', 'plan': self.state.output()}
        candidate = copy.deepcopy(self.state)
        action = candidate.actions[0]
        if event == 'goal_reached':
            candidate.actions.pop(0)
            candidate.current_room = action.target
            candidate.completed.append(action.action_id)
        else:
            action.attempts += 1
            candidate.paused = True
        validate_plan(candidate, self.environment)
        self._commit(candidate, {'event': event, 'action_id': action_id})
        return {'decision': 'accept', 'plan': self.state.output()}
