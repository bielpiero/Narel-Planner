from narel_planner.environment.goal_generator import generate_goal


def validate_plan(state, environment):
    if set(state.avoid) & set(state.prefer):
        raise ValueError('Conflicting spatial constraint and preference')
    if state.current_room in state.avoid:
        raise ValueError('Current room cannot be excluded without an explicit egress policy')
    start = state.current_room
    for action in state.actions:
        route = environment.route(start, action.target, state.avoid, state.prefer)
        if route is None:
            raise ValueError(f'No topological route from {start} to {action.target}')
        action.goal_pose = generate_goal(environment.rooms[action.target], environment.margin, environment.resolution)
        action.topological_route = route
        start = action.target
