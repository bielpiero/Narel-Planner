from narel_planner.core.semantic_action_plan import (
    build_sap,
    SemanticActionPlan,
    Constraint,
    ConstraintType,
    Preference,
    PreferenceType,
)

def ground(directives, room_data):
    valid_destinations, unknown_destinations = _validate_names(directives["destinations"], room_data)
    valid_constraint_targets, unknown_constraints = _validate_names(directives["constraints"], room_data)
    valid_preference_targets, unknown_preferences = _validate_names(directives["preferences"], room_data)

    plan = SemanticActionPlan(
        actions=build_sap(valid_destinations),
        constraints=[Constraint(constraint_type=ConstraintType.AVOID, target=name) for name in valid_constraint_targets],
        preferences=[Preference(preference_type=PreferenceType.SLOW, target=name) for name in valid_preference_targets],
    )

    unknown_names = {
        "destinations": unknown_destinations,
        "constraints": unknown_constraints,
        "preferences": unknown_preferences,
    }

    return plan, unknown_names

def _validate_names(room_names, room_data):
    valid = []
    unknown = []
    for room_name in room_names:
        room_name_lower = room_name.lower()
        if room_name_lower in room_data:
            valid.append(room_name_lower)
        else:
            unknown.append(room_name)
    return valid, unknown
