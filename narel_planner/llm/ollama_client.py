import json
import requests
from narel_planner.core.plan_operators import parse_operations


class OllamaClient:
    def __init__(self, model='phi3', url='http://localhost:11434', timeout=120, seed=42, temperature=0.0):
        self.model, self.url, self.timeout = model, url.rstrip('/'), timeout
        self.options = {'seed': seed, 'temperature': temperature}

    def generate(self, prompt):
        response = requests.post(self.url + '/api/generate', json={'model': self.model, 'prompt': prompt, 'stream': False, 'format': 'json', 'options': self.options}, timeout=self.timeout)
        response.raise_for_status()
        raw = response.json()['response']
        payload = json.loads(raw)
        parse_operations(payload)
        return payload
