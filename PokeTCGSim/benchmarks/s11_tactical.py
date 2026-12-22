"""Bounded S11-H functional comparison, never training or independent final.

Predeclared: 80 games, two fixed bases, ten cross-deck matchups, both first
players and candidate placements. Serial, 180 second cap. No fitting.
"""
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import sqlite3
import sys
from time import perf_counter

from poketcgsim.agents.evaluation import base_fingerprint
from poketcgsim.agents.tactical.policy import BASES, config, version_for
from poketcgsim.agents.versions import choose_version
from poketcgsim.replay.history import CARD_EFFECT_REVISION
from poketcgsim.simulation.batch import BatchConfig, run_batch
from poketcgsim.simulation.headless import PreparedDecks, run_headless
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot

ROOT = Path(__file__).resolve().parents[1]
DECKS = ('water', 'slowking', 'lucario', 'rayquaza', 'dragapult')


def write(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def verify_saved():
    """No game execution; verify copied configuration and final DB evidence."""
    old = json.loads((ROOT/'benchmarks/s11-h-tactical-results.json').read_text(encoding='utf-8'))
    new = json.loads((ROOT/'benchmarks/s11-h-tactical-v2-results.json').read_text(encoding='utf-8'))
    plan = json.loads((ROOT/'benchmarks/s11-h-tactical-v2-plan.json').read_text(encoding='utf-8'))
    matches = 0
    for before, after in zip(old['groups'], new['groups'], strict=True):
        base = after['base']
        if after['candidate'] != version_for(base) or plan['candidates'][base]['config'] != config(base):
            raise ValueError('Final H code/base differs from the frozen plan')
        def signature(r):
            return (tuple(r['decks']), r['first'], r['side'], r['outcome'], r['reason'], r['state_hash'], r['steps'], r['decisions'])
        expected = Counter(signature(r) for r in after['records'])
        if expected != Counter(signature(r) for r in before['records']):
            raise ValueError('Configuration copy fix changed functional results')
        actual = Counter()
        for side in (0, 1):
            db = ROOT/f'data/batch_runs/s11-h-smoke-v2/{base}-side{side}.ptcgbatch.sqlite3'
            con = sqlite3.connect(db.resolve().as_uri()+'?mode=ro', uri=True)
            try:
                for (raw,) in con.execute('select report from results order by id'):
                    r = json.loads(raw)
                    outcome = 'incomplete' if not r['completed'] else 'draw' if r['winner'] is None else 'win' if r['winner'] == side else 'loss'
                    if r['versions'][side] != after['candidate']:
                        raise ValueError('DB candidate differs')
                    actual[(tuple(r['decks']), r['first'], side, outcome, r['reason'], r['state_hash'], r['steps'], r['decisions'][side])] += 1
            finally:
                con.close()
        if expected != actual or sum(actual.values()) != 40:
            raise ValueError('Final DB records differ from the result')
        matches += 40
    if old['diagnostic_replays'] != new['diagnostic_replays']:
        raise ValueError('Configuration copy fix changed diagnostic decisions')
    proof = {'schema': 's11-h-verification-1', 'all_checks_passed': True,
             'new_games': 0, 'verified_final_db_records': matches,
             'configuration_copy_fix_identical_state_hashes': matches,
             'identical_diagnostic_replays': 5, 'weights_optimized': False}
    write(ROOT/'benchmarks/s11-h-verification.json', proof)
    print('verified 80 final DB records, 80 unchanged state hashes, 5 identical diagnostics; no new games')


def main():
    snapshot = load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
    started = perf_counter()
    plan = {'schema': 's11-h-functional-1', 'purpose': 'functional smoke; not strength/promotion evidence',
            'seed': 714000, 'pairs': list(combinations(DECKS, 2)), 'games': 80, 'workers': 1,
            'seconds_cap': 180, 'rules': CARD_EFFECT_REVISION, 'base_fingerprint': base_fingerprint(),
            'candidates': {base: {'version': version_for(base), 'config': config(base)} for base in BASES},
            'unit_seed_reservation': [713000, 713001, 713002], 'optimized': False}
    path = ROOT/'benchmarks/s11-h-tactical-v2-plan.json'
    encoded = json.loads(json.dumps(plan))
    if path.exists() and json.loads(path.read_text(encoding='utf-8')) != encoded:
        raise ValueError('Frozen H plan differs; do not silently rerun different candidates')
    write(path, plan)
    results = {'schema': 's11-h-functional-results-1', 'groups': [], 'diagnostic_replays': [], 'formal_adoption': False}
    for base in BASES:
        candidate = version_for(base)
        games = []
        for side in (0, 1):
            versions = (candidate, base) if side == 0 else (base, candidate)
            cfg = BatchConfig(20, tuple(combinations(DECKS, 2)), versions, seed=714000)
            db = ROOT/f'data/batch_runs/s11-h-smoke-v2/{base}-side{side}.ptcgbatch.sqlite3'
            summary = run_batch(snapshot, cfg, db, workers=1, stop_requested=lambda: perf_counter()-started >= 180)
            if summary['processed'] != 20:
                raise ValueError('H smoke stopped at its budget; no extra budget is granted')
            with sqlite3.connect(db.resolve().as_uri()+'?mode=ro', uri=True) as con:
                for (raw,) in con.execute('select report from results order by id'):
                    r = json.loads(raw)
                    outcome = 'incomplete' if not r['completed'] else 'draw' if r['winner'] is None else 'win' if r['winner'] == side else 'loss'
                    games.append({'decks': r['decks'], 'first': r['first'], 'side': side, 'outcome': outcome,
                        'reason': r['reason'], 'state_hash': r['state_hash'], 'decisions': r['decisions'][side],
                        'decision_seconds': r['decision_seconds'][side], 'steps': r['steps']})
        results['groups'].append({'base': base, 'candidate': candidate, 'games': len(games),
            'outcomes': dict(Counter(g['outcome'] for g in games)),
            'mean_candidate_decision_ms': 1000*sum(g['decision_seconds'] for g in games)/sum(g['decisions'] for g in games),
            'records': games})
        print('functional matches', base, len(games), flush=True)
    prepared = PreparedDecks(snapshot, DECKS)
    source = json.loads((ROOT/'benchmarks/s11-g-diagnosis-results.json').read_text(encoding='utf-8'))
    candidate = version_for(BASES[1])
    for saved in source['replays']:
        private = json.loads((ROOT/saved['private_trace']).read_text(encoding='utf-8'))
        report = private['saved_report']
        counts = Counter()
        case = []
        def inspect(before, decision, obs, after, events):
            if before.current != saved['side']:
                return
            new = choose_version(candidate, obs, saved['deck'], 'deck', report['ai_seed'])
            counts['decisions'] += 1
            counts['changed'] += new.selected.action != decision.selected.action
            if saved['deck'] == 'rayquaza' and before.step == 10:
                case.append({'step': 10, 'original': decision.selected.action.kind,
                    'candidate': new.selected.action.kind,
                    'original_action_base_score': decision.selected.score,
                    'original_action_candidate_score': next(c.score for c in new.candidates if c.action == decision.selected.action),
                    'chosen_score': new.selected.score,
                    'chosen_factors': [{'code': f.code, 'value': f.value} for f in new.selected.factors]})
        result = run_headless(prepared, tuple(report['decks']), tuple(report['versions']), report['seed'], report['first'],
                              ai_seed=report['ai_seed'], on_decision=inspect)
        if result['state_hash'] != saved['state_hash']:
            raise ValueError('Retained S11-G trajectory changed')
        results['diagnostic_replays'].append({'deck': saved['deck'], 'seed': report['seed'], 'matched_original_hash': True,
            'counts': dict(counts), 'rayquaza_case': case})
    results['seconds'] = perf_counter()-started
    results['unique_functional_games'] = 80
    results['retained_replays'] = 5
    results['optimized'] = False
    write(ROOT/'benchmarks/s11-h-tactical-v2-results.json', results)


if __name__ == '__main__':
    if sys.argv[1:] == ['--verify-only']:
        verify_saved()
    elif sys.argv[1:]:
        raise SystemExit('Usage: s11_tactical.py [--verify-only]')
    else:
        main()
