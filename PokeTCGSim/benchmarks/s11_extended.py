"""Predeclared S11 mutation-only experiment; never changes the formal AI."""
from dataclasses import asdict, replace
from pathlib import Path
import json

from poketcgsim.agents.evaluation import load_version
from poketcgsim.agents.optimize import SeedRange, write_json, compare_results
from poketcgsim.agents.search.config import SearchConfig
from poketcgsim.agents.training.pipeline import TrainingConfig, STATE, read_state, report
from poketcgsim.agents.training.resources import run_training
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot, content_hash


def configuration():
    return replace(TrainingConfig(), generations=3, candidates=3, workers=8,
        train=SeedRange(121000, 4), validation=SeedRange(131000, 8), final=SeedRange(141000, 24),
        optimizer_seed=211025, initial_parent='s9-b5337039ae3f268c',
        analysis_games=4, scenarios=4, comparison_samples=4, comparison_steps=160,
        search=SearchConfig(mode='hybrid', width=1, depth=1, samples=1, iterations=1, steps=2, rollout=1),
        patience=3, max_seconds=1800, max_memory_mib=4096)


def planned_games(config):
    fixed = 4  # Baseline, formal AI, fixed Hybrid, retained starting parent.
    opponents = sum(fixed+g*config.candidates for g in range(config.generations))
    each = 4*len(config.pairs)
    training = each*config.train.count*(config.candidates+1)*opponents
    validation = each*config.validation.count*2*opponents
    final = each*config.final.count*2*fixed
    return {'training': training, 'validation': validation, 'final': final,
            'total': training+validation+final, 'excludes_analysis_games': True}


def save_plan(config, destination, snapshot):
    config.validate()
    plan = {'experiment': 's11-extended-mutation-1', 'algorithm': 'mutation-and-selection/no-crossover',
        'config': asdict(config), 'planned_games': planned_games(config),
        'starting_parent': load_version(config.initial_parent), 'snapshot_hash': snapshot.content_hash,
        'selection': 'training only; frozen winner before independent generation validation',
        'final': '24 fresh seed clusters; freeze parent before final, do not tune from final results',
        'formal_adoption': False}
    if destination.exists():
        prior = json.loads(destination.read_text(encoding='utf-8'))
        if content_hash(prior) != content_hash(plan):
            raise ValueError('Predeclared experiment conditions differ')
    else:
        write_json(destination, plan)
    return plan


def export_result(state, destination, resumed):
    result = report(state)
    evaluations = state['evaluations']
    result['checkpoint_resume'] = resumed
    result['evaluations'] = {label: {'version': value['version'], 'summary': value['summary']}
                             for label, value in evaluations.items()}
    result['candidate_diagnostics'] = []
    for g in state['generations']:
        prefix = f'g{g["index"]}'
        control = evaluations.get(prefix+'-train-control')
        for i, version in enumerate(g['candidates']):
            value = evaluations.get(prefix+f'-train-{i}')
            if value is not None:
                result['candidate_diagnostics'].append({'generation': g['index'], 'version': version,
                    'parameters': load_version(version)['parameters'], 'training': value['summary'],
                    'training_comparison': compare_results(value, control), 'selected': g.get('selected') == version})
        for finding in result['generations'][g['index']].get('analysis', []):
            finding.pop('path', None)
    overall = [value['summary']['overall'] for value in evaluations.values()]
    result['total_scheduled_games'] = sum(v['games'] for v in overall)
    result['total_incomplete'] = sum(v['incomplete'] for v in overall)
    result['total_draws'] = sum(v['draws'] for v in overall)
    write_json(destination, result)
    return result


def main():
    root = Path(__file__).resolve().parents[1]
    directory = root/'data/training_runs/s11-extended-mutation-1'
    snapshot = load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
    config = configuration()
    save_plan(config, root/'benchmarks/s11-extended-plan.json', snapshot)
    marker = directory/'generation-resume-proof.json'
    def progress(value):
        if 'status' in value:
            print(value.get('status'), value.get('stage', ''),
                  f'{value.get("elapsed_seconds", 0):.1f}s', flush=True)
        elif 'batch' in value:
            b = value['batch']
            if b['processed'] == b['requested']:
                print(value['stage'], b['processed'], b['outcomes'], flush=True)
    if not (directory/STATE).exists():
        first = run_training(snapshot, directory, config, generation_limit=1, progress=progress)
        write_json(marker, {'paused': first['status'] == 'paused',
            'generations': len(first['generations']), 'parent': first['parent']})
    # A completed held-out evaluation is read without consuming another budget.
    final = (report(read_state(directory)) if read_state(directory)['status'] == 'finished' else
             run_training(snapshot, directory, config, progress=progress))
    resumed = marker.exists() and json.loads(marker.read_text(encoding='utf-8'))['paused']
    result = export_result(read_state(directory), root/'benchmarks/s11-extended-results.json', resumed)
    print(json.dumps({'status': final['status'], 'games': result['total_scheduled_games'],
        'incomplete': result['total_incomplete'], 'seconds': result['elapsed_seconds'],
        'final': result.get('final_assessment')}, ensure_ascii=False, indent=2), flush=True)
    if final['status'] != 'finished':
        raise SystemExit(2)


if __name__ == '__main__':
    main()
