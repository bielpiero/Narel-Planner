OPERATIONS = ('append', 'prepend', 'insert_before', 'replace_all', 'replace', 'remove', 'cancel', 'pause', 'resume', 'add_constraint', 'remove_constraint', 'add_preference', 'remove_preference', 'clarify')
FIELDS = {'append': {'targets'}, 'prepend': {'targets'}, 'insert_before': {'action_id', 'targets'}, 'replace_all': {'targets'}, 'replace': {'action_id', 'target'}, 'remove': {'action_id'}, 'cancel': set(), 'pause': set(), 'resume': set(), 'add_constraint': {'target'}, 'remove_constraint': {'target'}, 'add_preference': {'target'}, 'remove_preference': {'target'}, 'clarify': {'question'}}


def parse_operations(payload):
    if not isinstance(payload, dict) or set(payload) != {'operations'} or not isinstance(payload['operations'], list) or not payload['operations'] or len(payload['operations']) > 32:
        raise ValueError('Expected a nonempty operations list (maximum 32)')
    for op in payload['operations']:
        if not isinstance(op, dict) or not isinstance(op.get('op'), str) or op['op'] not in FIELDS or set(op) != FIELDS[op['op']] | {'op'}:
            raise ValueError('Unknown operation or invalid fields')
        for key, value in op.items():
            if key == 'targets':
                if not isinstance(value, list) or not 1 <= len(value) <= 32 or not all(isinstance(v, str) and v.strip() for v in value):
                    raise ValueError('Invalid targets')
            elif not isinstance(value, str) or not value.strip():
                raise ValueError('Invalid operation argument')
    if any(op['op'] == 'clarify' for op in payload['operations']) and len(payload['operations']) != 1:
        raise ValueError('Clarification must be a standalone operation')
    return payload['operations']
