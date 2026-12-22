"""Offline study verification. No games, no candidate reselection."""
from collections import Counter
from contextlib import closing
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from poketcgsim.agents.ablation.policy import version_id
from poketcgsim.agents.tactical.policy import version_for
from poketcgsim.agents.optimize import write_json
from s11_ablation import PLAN, LOCAL, OPPONENTS, PAIRS, SPLITS, BASE, FOCUS
from s11_ablation_analysis import read, load_records, rank_candidates
import sqlite3


def main():
    plan, state = read(PLAN), read(LOCAL/'study-state.json')
    if state.get('status') != 'finished': raise ValueError('Study not finished')
    for name, digest in plan['sources'].items():
        if sha256(Path(__file__).with_name(name).read_bytes()).hexdigest() != digest:
            raise ValueError('Frozen analysis/metric/driver source changed')
    if plan['h_versions'] != [version_for(b) for b in ('s6-heuristic-2', BASE)]:
        raise ValueError('Frozen H versions changed')
    for v in [*state['settings'].values(), *state['formal_settings'].values()]:
        if version_id(v['settings']) != v['version']: raise ValueError('Candidate settings mismatch')
    for split, maximum in [('screen', 6), ('compare', 2)]:
        selection = state['selections']['compare' if split == 'screen' else 'confirm']
        if rank_candidates(state, split, maximum)['selected'] != selection['selected']:
            raise ValueError('Selection differs from predeclared prior-stage rule')
    if set(k.split('/',1)[1] for k in state['evaluations'] if k.startswith('confirm/')) != set(['zero','full', *state['selections']['confirm']['selected']]):
        raise ValueError('Unexpected confirmation candidate')
    expected_labels = {'screen': set(state['settings']),
        'compare': set(['zero','full',*state['selections']['compare']['selected']]),
        'confirm': set(['zero','full',*state['selections']['confirm']['selected']]),
        'formal': set(['zero','full',*state['selections']['confirm']['selected']])}
    for split, labels in expected_labels.items():
        if {k.split('/',1)[1] for k in state['evaluations'] if k.startswith(split+'/')} != labels:
            raise ValueError('Missing/extra stage configuration')
    for label, cfg in state['formal_settings'].items():
        if cfg['settings']['multipliers'] != state['settings'][label]['settings']['multipliers']:
            raise ValueError('Formal transfer changed frozen multipliers')
    digest_rows, outcomes = [], Counter()
    zero_differences, dbs = 0, 0
    for key in state['evaluations']:
        split, label = key.split('/',1)
        start, count = SPLITS[split]
        opponents = (BASE,) if split == 'screen' else OPPONENTS
        expected = {(o, p, s, f, side) for o,p,s,f,side in product(opponents, PAIRS, range(start,start+count), (0,1), (0,1))}
        records = load_records(LOCAL/split, label, opponents)
        profile = state['formal_settings'][label] if split == 'formal' else state['settings'][label]
        if any(r['versions'][r['side']] != profile['version'] or r['versions'][1-r['side']] != r['opponent']
               or r['ai_seed'] != r['seed']+1000003 for r in records):
            raise ValueError('Recorded AI/version/seed differs')
        actual = [(r['opponent'], tuple(r['decks']), r['seed'], r['first'], r['side']) for r in records]
        if len(actual) != len(expected) or set(actual) != expected:
            raise ValueError('Missing/duplicate/unbalanced condition cell')
        for r in records:
            outcomes['completed' if r['completed'] else 'incomplete'] += 1
            outcomes['draws'] += r['completed'] and r['winner'] is None
            outcomes['errors'] += r['reason'] == 'error'
            if label == 'zero': zero_differences += r['tactical']['counts'].get('zero_guard_base_differences',0)
            digest_rows.append((key,r['opponent'],r['decks'],r['seed'],r['first'],r['side'],r['state_hash'],r['winner']))
    for db in LOCAL.rglob('*.sqlite3'):
        with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro', uri=True)) as con:
            if con.execute('pragma quick_check').fetchone()[0] != 'ok': raise ValueError('SQLite check failed')
        dbs += 1
    ledger = read(LOCAL/'operations.json')
    if ledger['seconds'] > 5400 or ledger['active']: raise ValueError('Budget/session state mismatch')
    proof = {'schema': 's11-i1-verification-1', 'all_checks_passed': True,
        'new_games': 0, 'balanced_condition_cells': True, 'total_games': len(digest_rows),
        'outcomes': dict(outcomes), 'sqlite_quick_check_files': dbs,
        'frozen_selections_match_prior_stage_rule': True, 'formal_multipliers_unchanged': True,
        'zero_guard_base_differences_observed': zero_differences,
        'h_ids_unchanged': plan['h_versions'], 'compute_seconds': ledger['seconds'],
        'outcome_digest': sha256(json.dumps(digest_rows,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()}
    proof['outcomes'].setdefault('incomplete',0)
    proof['verification_source_sha256'] = sha256(Path(__file__).read_bytes()).hexdigest()
    write_json(Path(__file__).with_name('s11-i1-verification.json'), proof)
    print(json.dumps(proof), flush=True)


if __name__ == '__main__': main()
