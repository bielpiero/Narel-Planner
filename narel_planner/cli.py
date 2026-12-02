import argparse
import json
from pathlib import Path
from narel_planner.core.plan_manager import PlanManager
from narel_planner.llm.ollama_client import OllamaClient
from narel_planner.llm.prompt_builder import build_prompt
from narel_planner.memory.persistent_memory import PersistentMemory
from narel_planner.paths import config_dir


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--map', type=Path, default=config_dir() / 'maps/simple_map.json')
    parser.add_argument('--initial-room', default='kitchen')
    parser.add_argument('--memory', type=Path, required=True)
    parser.add_argument('--model', default='phi3')
    parser.add_argument('--url', default='http://localhost:11434')
    args = parser.parse_args()
    manager = PlanManager(json.loads(args.map.read_text()), args.initial_room, PersistentMemory(args.memory))
    client = OllamaClient(args.model, args.url)
    print(json.dumps(manager.state.output(), indent=2))
    while True:
        try:
            instruction = input('Command (or /quit): ').strip()
        except (EOFError, KeyboardInterrupt):
            break
        if instruction == '/quit':
            break
        if not instruction:
            continue
        try:
            if instruction.startswith('/feedback '):
                _, event, action_id = instruction.split()
                result = manager.feedback(event, action_id)
            elif instruction.startswith('/json '):
                result = manager.apply(json.loads(instruction[6:]), instruction)
            else:
                result = manager.apply(client.generate(build_prompt(instruction, manager.state, manager.environment)), instruction)
            print(json.dumps(result, indent=2, ensure_ascii=False))
        except Exception as error:
            print(f'Error: {error}')


if __name__ == '__main__':
    main()
