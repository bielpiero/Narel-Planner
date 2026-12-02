import json
import os
import tempfile
from pathlib import Path
from narel_planner.memory.cognitive_state import CognitiveState


class PersistentMemory:
    def __init__(self, path):
        self.path = Path(path)

    def load(self):
        data = json.loads(self.path.read_text(encoding='utf-8'))
        if data['schema_version'] != 1:
            raise ValueError('Unsupported memory schema')
        return CognitiveState.from_dict(data['state'])

    def save(self, state):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=self.path.parent, prefix='.state-', suffix='.json')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as stream:
                json.dump({'schema_version': 1, 'state': state.to_dict()}, stream, indent=2, allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.path)
        finally:
            if os.path.exists(name):
                os.unlink(name)
