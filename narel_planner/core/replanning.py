from enum import Enum

class ReplanningDecision(Enum):
    RETRY = "retry"
    GIVE_UP = "give_up"

class ReplanningPolicy:
    def __init__(self, max_retries=2, retry_delay_seconds=2.0):
        self.max_retries = max_retries
        self.retry_delay_seconds = retry_delay_seconds

    def decide(self, outcome):
        if outcome.action.retry_count < self.max_retries:
            return ReplanningDecision.RETRY
        return ReplanningDecision.GIVE_UP
