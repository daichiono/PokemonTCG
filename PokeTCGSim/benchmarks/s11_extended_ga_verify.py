"""Offline verification of S11-F; never trains or consumes held-out seeds."""
from collections import Counter
from contextlib import closing
import argparse
import hashlib
import json
from math import ceil
import sqlite3

from s11_extended_ga import ROOT, LOCAL, PLAN, read, games, snapshot, supervise
from poketcgsim.agents.evolution.config import from_dict
from poketcgsim.agents.evolution.operators import (
    parameters, crossover, register_profile, diversity)
from poketcgsim.agents.evolution.pipeline import read_state, verify, make_identity
from poketcgsim.agents.optimize import condition, compare_results, write_json
from poketcgsim.storage.snapshot import content_hash
from poketcgsim.simulation.batch import run_lock


def seed_audit(plan):
    ranges = []
    for name in ('config', 'pilot_config'):
        c = from_dict(plan[name])
        for split in ('train', 'validation', 'final'):
            s = getattr(c, split)
            ranges.append((s.start, s.start+s.count*(1 if split == 'final' else c.generations)))
    count, highest = 0, 0
    for path in (ROOT/'data').rglob('*.ptcgbatch.sqlite3'):
        if LOCAL in path.parents:
            continue
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as db:
            row = db.execute("SELECT value FROM meta WHERE key='identity'").fetchone()
        c = json.loads(row[0])['config']
        a = c['seed']; b = a+ceil(c['total']/(2*len(c['pairs'])))
        assert not any(max(a, x) < min(b, y) for x,y in ranges)
        count += 1; highest = max(highest, b)
    state_count = 0
    for path in (ROOT/'data/training_runs').rglob('*state.json'):
        if LOCAL in path.parents:
            continue
        try:
            c = read(path)['identity']['config']
            for split in ('train','validation','final'):
                s = c[split]
                a = s['start']; b = a+s['count']*(1 if split == 'final' else c['generations'])
                assert not any(max(a,x) < min(b,y) for x,y in ranges)
            assert c['optimizer_seed'] not in (511026, 611025)
            state_count += 1
        except (KeyError,TypeError):
            continue
    return {'prior_batch_files':count,'highest_prior_batch_seed_exclusive':highest,
        'prior_training_checkpoints':state_count,'new_reserved_ranges':ranges,
        'match_ranges_and_optimizer_seeds_disjoint':True}


def verify_evaluation(value, split, config, opponents):
    records = value['records']
    assert len(records) == 240*split.count
    assert len({condition(r) for r in records}) == len(records)
    assert set(r['seed'] for r in records) == set(range(split.start, split.start+split.count))
    assert set(r['opponent'] for r in records) == set(opponents)
    cells = Counter((r['opponent'], tuple(r['decks']), r['seed'], r['first'], r['side']) for r in records)
    for opponent in opponents:
        for decks in config.pairs:
            for seed in range(split.start, split.start+split.count):
                for first in (0, 1):
                    for side in (0, 1):
                        assert cells[(opponent, decks, seed, first, side)] == 1
    assert all(r['completed'] for r in records)


def probe_saved_completion():
    """Exercise IPC/Job exit using finished SQLite batches; schedule zero games."""
    directory = LOCAL/'main'
    with run_lock(LOCAL/'main-operations'):
        config = from_dict(read(PLAN)['config'])
        state = read_state(directory)
        path = directory/'heldout-formal.json'
        verify_evaluation(read(path),config.final,config,state['fixed_opponents'])
        for opponent in range(4):
            for side in range(2):
                batch = directory/f'heldout-formal-o{opponent}-p{side}.ptcgbatch.sqlite3'
                with closing(sqlite3.connect(batch.as_uri()+'?mode=ro',uri=True)) as db:
                    assert db.execute('SELECT COUNT(*) FROM results').fetchone()[0] == 720
                    assert json.loads(db.execute("SELECT value FROM meta WHERE key='status'").fetchone()[0]) == 'finished'
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        count = games(directory)
        outcome = supervise('final',directory,config,60,'heldout-formal')
        assert outcome['result_received'] and outcome['reason'] is None
        assert games(directory) == count and hashlib.sha256(path.read_bytes()).hexdigest() == before
        proof = {'passed':True,'new_games':0,'small_completion_acknowledgement':True,
                 'identical_saved_result_sha256':before,'seconds':outcome['seconds']}
        write_json(directory/'ipc-recovery-proof.json',proof)
        print(proof)


def main():
    directory = LOCAL/'main'
    plan = read(PLAN)
    config = from_dict(plan['config'])
    state = read_state(directory)
    verify(state, make_identity(snapshot(), config))
    assert sum('decision' in g for g in state['generations']) == config.generations == 10
    assert len(state['evaluations']) == 160
    assert not any(label.startswith('final-') for label in state['evaluations'])
    crossovers = Counter()
    for g in state['generations']:
        index = g['index']
        assert len(g['children']) == 8 and len(g['population_before']) == 6
        assert len(g['population_selected']) == 6
        assert len(g['selection']['elites']) == 2
        assert set(g['selection']['elites']) <= set(g['population_selected'])
        assert content_hash(diversity(g['population_selected'], config.decks)) == content_hash(g['diversity'])
        assert g['diversity']['unique_genotypes'] == g['diversity']['unique_phenotypes'] == 6
        for v in g['population_before']+g['children']:
            verify_evaluation(state['evaluations'][g['training'][v]['label']], config.split('train', index), config, state['fixed_opponents'])
        for suffix in ('control', 'proposal'):
            verify_evaluation(state['evaluations'][f'g{index}-validation-{suffix}'], config.split('validation',index),config,state['fixed_opponents'])
        for v in g['children']:
            individual = state['individuals'][v]
            if individual['crossover']:
                trace = individual['crossover']
                left,right = individual['parents']
                document, reproduced = crossover(parameters(left), parameters(right), config.decks, trace['kind'], trace['seed'])
                assert reproduced == trace
                assert register_profile(document) == individual['crossover_base']
                crossovers[trace['kind']] += 1
    frozen = read(directory/'s11-f-final-freeze.json')
    assert frozen['working_parent'] == state['parent'] and frozen['no_more_training']
    finals = {label:read(directory/f'{label}.json') for label in frozen['versions']}
    for label,value in finals.items():
        assert value['version'] == frozen['versions'][label]
        verify_evaluation(value,config.final,config,state['fixed_opponents'])
    result = read(ROOT/'benchmarks/s11-f-extended-ga-results.json')
    assert result['study_status'] == 'finished' and result['formal_adoption'] is False
    assert games(directory) == result['total_games'] == 103680
    assert result['operations']['compute_seconds'] < config.max_seconds
    contrasts = [('working_vs_formal','heldout-working','heldout-formal'),
                     ('working_vs_start','heldout-working','heldout-start'),
                     ('start_vs_formal','heldout-start','heldout-formal')]
    deck_comparisons = {}
    for name,a,b in contrasts:
        assert content_hash(compare_results(finals[a],finals[b])) == content_hash(result['final_comparisons'][name])
        deck_comparisons[name] = {}
        for deck in config.decks:
            left = {'records':[r for r in finals[a]['records'] if r['decks'][r['side']] == deck]}
            right = {'records':[r for r in finals[b]['records'] if r['decks'][r['side']] == deck]}
            comparison = compare_results(left,right)
            assert abs(comparison['win_rate_delta']-result['final_comparisons'][name]['by_deck_delta'][deck]) < 1e-12
            deck_comparisons[name][deck] = comparison
    write_json(ROOT/'benchmarks/s11-f-deck-comparisons.json', {
        'schema':'s11-f-deck-comparisons-1','seed_clusters':24,
        'interval_method':'unchanged paired-seed bootstrap, 2000 samples; descriptive, no multiplicity adjustment',
        'contrasts':deck_comparisons})
    # Public digest of deterministic outcomes; no raw records are published.
    digest = hashlib.sha256()
    for label,value in sorted({**state['evaluations'], **finals}.items()):
        for record in sorted(value['records'], key=condition):
            stable = [label, condition(record), record['completed'], record['winner'], record['state_hash']]
            digest.update(json.dumps(stable,ensure_ascii=False,separators=(',',':')).encode())
    database_count = 0
    for path in directory.glob('*.ptcgbatch.sqlite3'):
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
            assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        database_count += 1
    assert database_count == 1304
    all_evaluations = {**state['evaluations'], **finals}
    assert sum(len(v['records']) for v in all_evaluations.values()) == 103680
    telemetry = [json.loads(line) for line in (directory/'telemetry.jsonl').read_text().splitlines()]
    generation_load = []
    for index in range(1,11):
        samples = [v for v in telemetry if v['task']=='train' and v['target']==index]
        assert samples
        generation_load.append({'generation':index,'samples':len(samples),
            'cpu_mean_percent':sum(v['cpu_total_percent'] for v in samples)/len(samples),
            'cpu_max_percent':max(v['cpu_total_percent'] for v in samples),
            'job_peak_commit_mib':max(v['job_peak_commit_mib'] for v in samples if v['job_peak_commit_mib'] is not None),
            'cpu_temperature_c':None})
    proof = {'schema':'s11-f-offline-verification-1','all_checks_passed':True,
        'games':103680,'training_evaluations':140,'validation_evaluations':20,'heldout_evaluations':3,
        'balanced_seed_pair_first_side_opponent_cells':True,'all_completed':True,
        'identical_saved_and_reconstructed_crossover_masks':True,'crossovers':dict(crossovers),
        'unique_population_each_generation':6,'elite_count_each_generation':2,
        'automatic_s11e_final_not_consumed':True,'formal_ai_unchanged':True,
        'saved_result_ipc_probe':read(directory/'ipc-recovery-proof.json'),
        'total_draws':sum(v['summary']['overall']['draws'] for v in all_evaluations.values()),
        'total_incomplete':sum(v['summary']['overall']['incomplete'] for v in all_evaluations.values()),
        'generation_load':generation_load,
        'sqlite_integrity_checked_files':database_count,
        'deterministic_outcome_digest':'sha256:'+digest.hexdigest(),
        'seed_audit':seed_audit(plan),
        'driver_sha256':hashlib.sha256((ROOT/'benchmarks/s11_extended_ga.py').read_bytes()).hexdigest()}
    write_json(ROOT/'benchmarks/s11-f-verification.json',proof)
    print(proof)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--probe-ipc',action='store_true',help='Only with completed formal batches and no other active runner')
    if parser.parse_args().probe_ipc:
        probe_saved_completion()
    else:
        main()
