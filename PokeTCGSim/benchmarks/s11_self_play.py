"""S11 multi-generation integration measurement; private data stays in data/."""
from dataclasses import replace
import json
from pathlib import Path

from poketcgsim.agents.optimize import SeedRange, write_json
from poketcgsim.agents.search.config import SearchConfig
from poketcgsim.agents.training.pipeline import TrainingConfig, STATE, read_state
from poketcgsim.agents.training.resources import run_training
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot


def main():
    snapshot = load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
    root = Path(__file__).resolve().parents[1]
    directory = root/'data/training_runs/s11-integration-final'
    config = replace(TrainingConfig(), generations=2, candidates=1, workers=4,
        train=SeedRange(101000, 1), validation=SeedRange(102000, 2), final=SeedRange(103000, 2),
        analysis_games=2, scenarios=2, comparison_steps=40,
        search=SearchConfig(mode='hybrid', width=1, depth=1, samples=1, iterations=1, steps=2, rollout=1),
        max_seconds=1800)
    def progress(value):
        if 'status' in value:
            print(value.get('status'), value.get('stage', ''), flush=True)
    first = None
    if not (directory/STATE).exists():
        first = run_training(snapshot, directory, config, generation_limit=1, progress=progress)
        print('First generation checkpoint:', first['status'], flush=True)
    final = run_training(snapshot, directory, config, progress=progress)
    state = read_state(directory)
    summary = {k: v for k, v in final.items() if k != 'identity'}
    summary['identity'] = final['identity']
    summary['checkpoint_resume'] = first is not None and first['status'] == 'paused'
    summary['evaluations'] = {label: {'version': item['version'], 'summary': item['summary']}
                              for label, item in state['evaluations'].items()}
    summary['total_scheduled_games'] = sum(item['summary']['overall']['games'] for item in state['evaluations'].values())
    summary['total_incomplete'] = sum(item['summary']['overall']['incomplete'] for item in state['evaluations'].values())
    # Only public aggregate measurements and parameter identities are tracked.
    for generation in summary['generations']:
        for finding in generation.get('analysis', []):
            finding.pop('path', None)
    write_json(root/'benchmarks/s11-self-play-results.json', summary)
    print(json.dumps({'status': summary['status'], 'games': summary['total_scheduled_games'],
        'incomplete': summary['total_incomplete'], 'seconds': summary['elapsed_seconds'],
        'parent': summary['parent']}, indent=2), flush=True)


if __name__ == '__main__':
    main()
