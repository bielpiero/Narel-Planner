import argparse
import csv
import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from narel_planner.core.plan_manager import PlanManager
from narel_planner.llm.ollama_client import OllamaClient
from narel_planner.llm.prompt_builder import build_prompt, MODES
from narel_planner.memory.persistent_memory import PersistentMemory
from narel_planner.paths import config_dir, results_dir


def snapshot(manager):
    s = manager.state
    return {'targets': [a.target for a in s.actions], 'avoid': s.avoid, 'prefer': s.prefer, 'paused': s.paused, 'current_room': s.current_room}


def run(scenarios, map_data, output, modes, repetitions, client=None):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    rows = []
    with (output / 'traces.jsonl').open('w', encoding='utf-8') as stream:
        for mode in modes:
            for repetition in range(repetitions):
                for scenario in scenarios:
                    with TemporaryDirectory() as tmp:
                        memory = PersistentMemory(Path(tmp) / 'state.json')
                        manager = PlanManager(map_data, scenario['initial_room'], memory)
                        for index, step in enumerate(scenario['steps']):
                            before = manager.state.to_dict()
                            started = time.perf_counter()
                            payload = None
                            error = None
                            try:
                                if step.get('event') == 'restart':
                                    manager = PlanManager(map_data, scenario['initial_room'], memory)
                                    result = {'decision': 'accept', 'plan': manager.state.output()}
                                elif 'event' in step:
                                    result = manager.feedback(step['event'], step['action_id'])
                                else:
                                    payload = client.generate(build_prompt(step['instruction'], manager.state, manager.environment, mode)) if client else step['operations']
                                    result = manager.apply(payload, step['instruction'])
                            except Exception as exc:
                                error = str(exc)
                                result = {'decision': 'error', 'plan': manager.state.output()}
                            elapsed = time.perf_counter() - started
                            actual = snapshot(manager)
                            expected = step['expected']
                            correct = result['decision'] == expected['decision'] and all(actual[k] == v for k, v in expected.items() if k != 'decision')
                            retained = set(step.get('preserve_ids', []))
                            present = {a.action_id for a in manager.state.actions}
                            row = {'mode': mode, 'repetition': repetition, 'scenario': scenario['id'], 'step': index + 1, 'kind': step.get('event', 'command'), 'decision': result['decision'], 'exact_match': int(correct), 'preserved': len(retained & present), 'preservation_total': len(retained), 'latency_seconds': elapsed, 'error': error or ''}
                            rows.append(row)
                            stream.write(json.dumps({**row, 'input': step, 'payload': payload, 'before': before, 'after': manager.state.to_dict(), 'output': result}, ensure_ascii=False) + '\n')
    with (output / 'metrics.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = []
    for mode in modes:
        subset = [r for r in rows if r['mode'] == mode]
        commands = [r for r in subset if r['kind'] == 'command']
        denom = sum(r['preservation_total'] for r in subset)
        summary.append({'mode': mode, 'steps': len(subset), 'exact_match': sum(r['exact_match'] for r in subset) / len(subset), 'command_exact_match': sum(r['exact_match'] for r in commands) / len(commands) if commands else None, 'task_preservation': sum(r['preserved'] for r in subset) / denom if denom else None, 'errors': sum(r['decision'] == 'error' for r in subset), 'mean_latency_seconds': sum(r['latency_seconds'] for r in subset) / len(subset)})
    (output / 'summary.json').write_text(json.dumps({'backend': 'ollama' if client else 'oracle_replay', 'model': client.model if client else None, 'options': client.options if client else None, 'repetitions': repetitions, 'summary': summary}, indent=2), encoding='utf-8')
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--backend', choices=['replay', 'ollama'], default='replay')
    parser.add_argument('--model', default='phi3')
    parser.add_argument('--url', default='http://localhost:11434')
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--temperature', type=float, default=0.0)
    parser.add_argument('--repetitions', type=int, default=1)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--scenarios', type=Path, default=Path(__file__).resolve().parents[2] / 'benchmarks/scenarios.json')
    parser.add_argument('--map', type=Path, default=config_dir() / 'maps/simple_map.json')
    args = parser.parse_args()
    if args.repetitions < 1:
        parser.error('Repetitions must be positive')
    client = OllamaClient(args.model, args.url, seed=args.seed, temperature=args.temperature) if args.backend == 'ollama' else None
    summary = run(json.loads(args.scenarios.read_text()), json.loads(args.map.read_text()), args.output, MODES if client else ('oracle_replay',), args.repetitions, client)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
