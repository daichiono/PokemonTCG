"""Predeclared, equal-match-budget A/B/C comparison and small acceptance run."""
import argparse
from dataclasses import asdict, replace
from pathlib import Path
import json

from poketcgsim.agents.evaluation import load_version
from poketcgsim.agents.evolution.operators import register_profile, publication_lock
from poketcgsim.agents.evolution.config import EvolutionConfig
from poketcgsim.agents.evolution.pipeline import STATE, read_state
from poketcgsim.agents.evolution.resources import run_training
from poketcgsim.agents.training.pipeline import report
from poketcgsim.agents.optimize import SeedRange, write_json, compare_results, condition
from poketcgsim.agents.search.config import SearchConfig
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot, content_hash


def configs(small):
    base = EvolutionConfig(population_size=3, candidates=3, generations=3, patience=3,
        initial_parent='s9-b5337039ae3f268c',
        initial_population=('s9-0818808c6a5e3d27', 's9-72c0001a127df8e1'),
        optimizer_seed=511025, train=SeedRange(312000, 1), validation=SeedRange(322000, 3),
        final=SeedRange(332000, 8), workers=4, max_seconds=3600, max_memory_mib=4096,
        analysis_games=2, scenarios=2, comparison_samples=2, comparison_steps=40,
        crossover_rate=75, crossover_kind='mixed',
        search=SearchConfig(mode='hybrid', width=1, depth=1, samples=1, iterations=1, steps=2, rollout=1))
    if small:
        base = replace(base, decks=('dragapult',), candidates=2, generations=2,
            train=SeedRange(212000, 1), validation=SeedRange(222000, 2), final=SeedRange(232000, 2),
            workers=2, max_seconds=600, analysis_games=1, scenarios=1, comparison_steps=2,
            crossover_rate=100)
    return [replace(base, mode=mode) for mode in 'ABC']


def restore_archive(root):
    # Restore only known, content-addressed parameters, never infer a missing AI.
    prior = json.loads((root/'benchmarks/s11-extended-results.json').read_text(encoding='utf-8'))
    documents = {item['version']: item['parameters'] for item in prior['candidate_diagnostics']}
    plan = json.loads((root/'benchmarks/s11-extended-plan.json').read_text(encoding='utf-8'))
    documents[plan['starting_parent']['version']] = plan['starting_parent']['parameters']
    for version in (configs(False)[0].initial_parent, *configs(False)[0].initial_population):
        if register_profile(documents[version]) != version:
            raise ValueError('保存済み親のソース/パラメータ指紋が一致しません')


def plan(configurations, snapshot):
    per = configurations[0]
    opponents = 4  # Baseline, formal, fixed Hybrid and the retained anchor.
    unit = len(per.pairs)*4*opponents
    return {'schema': 's11-e-comparison-1', 'configs': [asdict(c) for c in configurations],
        'snapshot': snapshot.content_hash, 'inputs': {v: load_version(v) for v in
            (per.initial_parent, *per.initial_population)},
        'budget_each': {'training': unit*per.train.count*per.training_slots*per.generations,
            'validation': unit*per.validation.count*2*per.generations,
            'final': unit*per.final.count*2},
        'normalization': 'A: one parent and N+P-1 offspring; B/C: P parents and N offspring',
        'final_selection': 'last generation training proposal, frozen before final; validation gates remain unchanged',
        'formal_adoption': False}


def aggregate(state):
    result = report(state)
    result['evaluations'] = {label: {k: v for k, v in value.items() if k != 'records'}
                             for label, value in state['evaluations'].items()}
    result['total_games'] = sum(v['summary']['overall']['games'] for v in state['evaluations'].values())
    result['total_incomplete'] = sum(v['summary']['overall']['incomplete'] for v in state['evaluations'].values())
    result['total_draws'] = sum(v['summary']['overall']['draws'] for v in state['evaluations'].values())
    for g in result['generations']:
        for finding in g.get('analysis', []):
            finding.pop('path', None)
    return result


def ancestral_crossovers(individuals, version):
    pending, seen, crossed = [version], set(), []
    while pending:
        current = pending.pop()
        if current in seen:
            continue
        seen.add(current)
        individual = individuals[current]
        if individual.get('crossover'):
            crossed.append(current)
        pending.extend(individual.get('parents', []))
    return sorted(crossed)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--small', action='store_true')
    parser.add_argument('--method', choices=tuple('ABC'), help='比較実験の1方式だけを実行（独立プロセスで併走可能）')
    args = parser.parse_args()
    if args.small and args.method:
        raise ValueError('小規模検証はA/B/Cと再現検証を一緒に実行してください')
    root = Path(__file__).resolve().parents[1]
    restore_archive(root)
    snapshot = load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
    configurations = configs(args.small)
    name = 's11-e-small-v2' if args.small else 's11-e-comparison-v2'
    destination = root/'benchmarks'/f'{name}-plan.json'
    declared = plan(configurations, snapshot)
    with publication_lock():
        if destination.exists():
            if content_hash(json.loads(destination.read_text(encoding='utf-8'))) != content_hash(declared):
                raise ValueError('事前計画が一致しません')
        else:
            write_json(destination, declared)
    methods, states = {}, {}
    for config in configurations:
        if args.method and config.mode != args.method:
            continue
        directory = root/'data/training_runs'/name/config.mode
        def progress(value):
            if 'status' in value:
                print(config.mode, value['status'], value.get('stage', ''),
                      f'{value.get("elapsed_seconds",0):.1f}s', flush=True)
        # Small acceptance run checks a partial-batch stop and a generation stop.
        if args.small and not (directory/STATE).exists():
            seen_batch = [False]
            def partial(value):
                progress(value)
                if 'batch' in value and value['batch']['processed']:
                    seen_batch[0] = True
            paused = run_training(snapshot, directory, config, progress=partial,
                                  stop_requested=lambda: seen_batch[0])
            if paused['status'] != 'paused':
                raise ValueError('部分対戦停止の検証に失敗しました')
        if not (directory/'generation-resume-proof.json').exists():
            first = run_training(snapshot, directory, config, generation_limit=1, progress=progress)
            write_json(directory/'generation-resume-proof.json', {'status': first['status'],
                'completed_generations': sum('decision' in g for g in first['generations'])})
        result = run_training(snapshot, directory, config, progress=progress)
        state = read_state(directory)
        methods[config.mode], states[config.mode] = aggregate(state), state
        if result['status'] != 'finished':
            raise ValueError(f'{config.mode} が完了していません。保存条件で再開してください')
        write_json(root/'benchmarks'/f'{name}-{config.mode}.json', methods[config.mode])
    if args.method:
        print(json.dumps({'mode': args.method, 'games': methods[args.method]['total_games'],
            'final': methods[args.method]['final_assessment']}, ensure_ascii=False, indent=2), flush=True)
        return
    expected = sum(declared['budget_each'].values())
    if any(m['total_games'] != expected for m in methods.values()):
        raise ValueError('A/B/Cの実対戦予算が一致しません')
    initial = [m['initial_population'] for m in methods.values()]
    if initial[0] != initial[1] or initial[1] != initial[2]:
        raise ValueError('初期集団が一致しません')
    control = {condition(r): r['state_hash'] for r in states['A']['evaluations']['final-control']['records']}
    for mode in 'BC':
        observed = {condition(r): r['state_hash'] for r in states[mode]['evaluations']['final-control']['records']}
        if control != observed:
            raise ValueError('対照AIの対応対戦結果が一致しません')
    reproducible = None
    if args.small:
        # Compare the twice-paused parallel C run with a fresh uninterrupted serial run.
        replica_config = replace(configurations[-1], workers=1)
        replica_directory = root/'data/training_runs'/name/'C-serial-replica'
        replica = run_training(snapshot, replica_directory, replica_config)
        original = states['C']
        replayed = read_state(replica_directory)
        if (replica['status'] != 'finished' or original['individuals'] != replayed['individuals'] or
            original['generations'] != replayed['generations']):
            raise ValueError('直列/並列・停止再開の集団/親子関係が一致しません')
        def outcomes(state):
            return {label: {condition(r): (r['completed'], r['winner'], r['state_hash']) for r in e['records']}
                    for label, e in state['evaluations'].items()}
        if outcomes(original) != outcomes(replayed):
            raise ValueError('直列/並列・停止再開の対戦結果が一致しません')
        reproducible = {'paused_parallel_workers': 2, 'uninterrupted_serial_workers': 1,
            'identical_individuals_generations_outcomes_and_state_hashes': True,
            'additional_verification_games': aggregate(replayed)['total_games']}
    comparisons = {f'{a}_vs_{b}': compare_results(states[a]['evaluations']['final-proposal'],
                                               states[b]['evaluations']['final-proposal'])
                   for a, b in (('B', 'A'), ('C', 'A'), ('C', 'B'))}
    summary = {'plan': declared, 'equal_games': expected, 'total_games': expected*3,
        'same_initial_population': True, 'identical_final_controls': True,
        'methods': {mode: {'candidate': m['frozen'], 'final': m['final_assessment'],
            'final_summary': m['evaluations']['final-proposal']['summary'],
            'draws': m['total_draws'], 'incomplete': m['total_incomplete'],
            'seconds': m['elapsed_seconds'], 'population_diversity': [g['diversity'] for g in m['generations']],
            'validated_updates': sum(g['decision']['accepted_for_training'] for g in m['generations']),
            'reused_parent_updates': sum(g['decision']['accepted_for_training'] and
                m['individuals'][g['proposal']].get('origin') == 'reused' for g in m['generations']),
            'generated_parent_updates': sum(g['decision']['accepted_for_training'] and
                m['individuals'][g['proposal']].get('origin') != 'reused' for g in m['generations']),
            'final_birth_generation': m['individuals'][m['frozen']['version']]['generation'],
            'final_origin': m['individuals'][m['frozen']['version']].get('origin', 'generated'),
            'final_ancestral_crossovers': ancestral_crossovers(m['individuals'], m['frozen']['version']),
            'crossovers': {kind: sum(i.get('crossover') is not None and i['crossover']['kind'] == kind
                for i in m['individuals'].values()) for kind in ('uniform', 'block')}} for mode, m in methods.items()},
        'paired_method_comparisons': comparisons, 'formal_adoption': False}
    summary['reproducibility_verification'] = reproducible
    write_json(root/'benchmarks'/f'{name}-results.json', summary)
    print(json.dumps(summary['methods'], ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    main()
