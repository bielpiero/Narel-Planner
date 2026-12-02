from dataclasses import dataclass
from enum import Enum

class FailureReason(Enum):
    REJECTED_BY_NAV2 = "rejected_by_nav2"
    NOT_REACHED = "not_reached"

@dataclass
class ActionOutcome:
    action: object
    succeeded: bool
    reason: FailureReason = None

    def to_dict(self):
        return {
            "target": self.action.target,
            "succeeded": self.succeeded,
            "reason": self.reason.value if self.reason is not None else None,
        }

class ExecutionFeedbackManager:
    def __init__(self):
        self.outcomes = []

    def record_success(self, action):
        outcome = ActionOutcome(action=action, succeeded=True)
        self.outcomes.append(outcome)
        return outcome

    def record_failure(self, action, reason):
        outcome = ActionOutcome(action=action, succeeded=False, reason=reason)
        self.outcomes.append(outcome)
        return outcome
