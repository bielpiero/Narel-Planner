class VirtualExecutor:
    def __init__(self, planner):
        self.planner = planner

    def dispatch(self):
        state = self.planner.state
        if not state.actions or state.paused:
            return None
        return state.output()['active_action']

    def inject(self, event, action_id):
        return self.planner.feedback(event, action_id)
