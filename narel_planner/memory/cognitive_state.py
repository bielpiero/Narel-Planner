from dataclasses import dataclass, field, asdict


@dataclass
class PlannedAction:
    action_id: str
    target: str
    goal_pose: dict = field(default_factory=dict)
    topological_route: list = field(default_factory=list)
    attempts: int = 0


@dataclass
class CognitiveState:
    current_room: str
    revision: int = 0
    next_action_id: int = 1
    actions: list = field(default_factory=list)
    avoid: list = field(default_factory=list)
    prefer: list = field(default_factory=list)
    paused: bool = False
    history: list = field(default_factory=list)
    completed: list = field(default_factory=list)
    map_signature: str = ''

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        return cls(**{**data, 'actions': [PlannedAction(**a) for a in data['actions']]})

    def output(self):
        actions = [dict(asdict(a), status='paused' if self.paused and i == 0 else 'active' if i == 0 else 'pending', type='navigate') for i, a in enumerate(self.actions)]
        return {'revision': self.revision, 'current_room': self.current_room, 'status': 'paused' if self.paused else 'ready' if actions else 'idle', 'active_action': actions[0] if actions else None, 'pending_actions': actions[1:], 'constraints': [{'type': 'avoid', 'target': x} for x in self.avoid], 'preferences': [{'type': 'prefer_region', 'target': x} for x in self.prefer]}
