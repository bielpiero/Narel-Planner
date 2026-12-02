from dataclasses import dataclass, field
from enum import Enum

class ActionType(Enum):
    GOTO = "GoTo"

class ActionStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    FAILED = "failed"

class ConstraintType(Enum):
    AVOID = "avoid"

class PreferenceType(Enum):
    SLOW = "slow"

@dataclass
class SemanticAction:
    action_type: ActionType
    target: str
    status: ActionStatus = ActionStatus.PENDING
    retry_count: int = 0

    def to_dict(self):
        return {
            "action_type": self.action_type.value,
            "target": self.target,
            "status": self.status.value,
            "retry_count": self.retry_count,
        }

@dataclass
class Constraint:
    constraint_type: ConstraintType
    target: str

    def to_dict(self):
        return {
            "constraint_type": self.constraint_type.value,
            "target": self.target,
        }

@dataclass
class Preference:
    preference_type: PreferenceType
    target: str

    def to_dict(self):
        return {
            "preference_type": self.preference_type.value,
            "target": self.target,
        }

@dataclass
class SemanticActionPlan:
    actions: list[SemanticAction] = field(default_factory=list)
    constraints: list[Constraint] = field(default_factory=list)
    preferences: list[Preference] = field(default_factory=list)

def build_sap(room_names):
    return [SemanticAction(action_type=ActionType.GOTO, target=room_name) for room_name in room_names]
