"""S11-G post-hoc diagnosis. Read-only source DBs; no training or promotion.

Five deterministic loss replays from training data, never heldout seeds.
Private decision details stay under data/training_runs/s11-g-diagnosis.
"""
from collections import Counter, defaultdict
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import sys
from statistics import mean
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT/'data/training_runs/s11-f-extended-ga/main'
WORKING = 's9-8ba8620b63aa239f'
DECKS = ('water', 'slowking', 'lucario', 'rayquaza', 'dragapult')


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False)+'\n', encoding='utf-8')


def summarize(records):
    counts = Counter(r['outcome'] for r in records)
    return {'games': len(records), 'outcomes': dict(counts),
            'first_attack_missing': sum(r['attack'] is None for r in records),
            'mean_first_attack_turn_observed': mean([r['attack'] for r in records if r['attack'] is not None]) if any(r['attack'] is not None for r in records) else None,
            'reasons': dict(Counter(r['reason'] for r in records))}


def verify_saved():
    """Check cached evidence against original DBs, without game execution or writes."""
    result = read(ROOT/'benchmarks/s11-g-diagnosis-results.json')
    for label in ('formal', 'start', 'working'):
        source = MAIN/f'heldout-{label}.json'
        if sha256(source.read_bytes()).hexdigest() != result['heldout'][label]['sha256']:
            raise ValueError('Heldout source changed')
        expected = Counter((tuple(r['decks']), r['seed'], r['first'], r['state_hash'], r['winner'], r['completed'], r['reason'])
                           for r in read(source)['records'])
        actual = Counter()
        for db in sorted(MAIN.glob(f'heldout-{label}-*.sqlite3')):
            with sqlite3.connect(db.resolve().as_uri()+'?mode=ro', uri=True) as con:
                for (raw,) in con.execute('select report from results'):
                    r = json.loads(raw)
                    actual[(tuple(r['decks']), r['seed'], r['first'], r['state_hash'], r['winner'], r['completed'], r['reason'])] += 1
        if expected != actual or sum(actual.values()) != 5760:
            raise ValueError('Cached heldout records differ from source DBs')
        for deck in DECKS:
            if result['heldout'][label]['groups'][deck]['games'] != 1152:
                raise ValueError('Unequal deck denominator')
    for item in result['saved_scenarios']:
        if sha256((ROOT/item['source']).read_bytes()).hexdigest() != item['sha256']:
            raise ValueError('Saved scenario changed')
    for replay in result['replays']:
        private = read(ROOT/replay['private_trace'])
        if private['saved_report']['state_hash'] != replay['state_hash'] or not replay['exact_match']:
            raise ValueError('Loss trace mismatch')
        if 'comparison' in replay:
            from poketcgsim.agents.counterfactual import summarize_pairs
            comparison = read(ROOT/f"data/training_runs/s11-g-diagnosis/{replay['deck']}-comparison.json")
            if summarize_pairs(comparison['pairs'], comparison['actor']) != replay['comparison']['summary']:
                raise ValueError('Counterfactual summary mismatch')
    print(f"verified 17280 source DB records, {len(result['saved_scenarios'])} scenario hashes, "
          f"{len(result['replays'])} cached loss traces, {result['counterfactual_pairs']} paired rollouts; no new games")


def main():
    started = perf_counter()
    output = {'schema': 's11-g-diagnosis-1', 'post_hoc': True,
              'not_independent_evaluation': True, 'new_training_games': 0,
              'heldout': {}, 'saved_scenarios': [], 'replays': []}
    for label in ('formal', 'start', 'working'):
        source = MAIN/f'heldout-{label}.json'
        doc = read(source)
        groups = defaultdict(list)
        for r in doc['records']:
            # Evaluation records include the candidate's side, independent of placement.
            side = r['side']
            outcome = 'incomplete' if not r['completed'] else 'draw' if r['winner'] is None else 'win' if r['winner'] == side else 'loss'
            item = {'outcome': outcome, 'attack': r['first_attack'], 'reason': r['reason']}
            deck = r['decks'][side]
            for key in (deck, deck+'/vs/'+r['decks'][1-side], deck+'/first/'+str(side == r['first']), deck+'/'+outcome):
                groups[key].append(item)
        output['heldout'][label] = {'version': doc['version'], 'sha256': sha256(source.read_bytes()).hexdigest(),
                                   'groups': {k: summarize(v) for k, v in sorted(groups.items())}}
    unique = set()
    for p in sorted((ROOT/'data').rglob('*.ptcgscenario.json')):
        if 's11-g-diagnosis' in p.parts:
            continue
        d = read(p)
        actor = d['original_action']['actor']
        key = (d['state_hash'], actor, d['category'])
        duplicate = key in unique
        unique.add(key)
        output['saved_scenarios'].append({'source': p.relative_to(ROOT).as_posix(),
            'sha256': sha256(p.read_bytes()).hexdigest(), 'deck': d['decks'][actor]['deck_id'],
            'category': d['category'], 'seed': d['seed'], 'version': d['ai_version'],
            'step': d['step_before'], 'state_hash': d['state_hash'], 'duplicate_state_category': duplicate,
            'summary': d['comparison']['summary'] if d.get('comparison') else None})
    from poketcgsim.agents.common_strategy import attack_needed, apparent_threat
    from poketcgsim.agents.policy import Heuristic
    from poketcgsim.simulation.headless import PreparedDecks, run_headless
    from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS, load_snapshot
    from poketcgsim.simulation.batch import BatchConfig, identity, compatible_identity
    from poketcgsim.replay.history import ReplayHistory, printing_hash
    from poketcgsim.agents.counterfactual import compare_decision
    snapshot = load_snapshot(DEFAULT_SCHEMAS.parent/'seed/dashboard.json')
    prepared = PreparedDecks(snapshot, DECKS)
    selected = {}
    # Lexicographic first loss per deck, only g9 training parent/child DBs.
    # No tactical severity or heldout result is used to select trajectories.
    for db in sorted(MAIN.glob('g9-*.sqlite3')):
        if 'validation' in db.name:
            continue
        with sqlite3.connect(db.resolve().as_uri()+'?mode=ro', uri=True) as con:
            stored = json.loads(con.execute("select value from meta where key='identity'").fetchone()[0])
            for (raw,) in con.execute('select report from results order by id'):
                r = json.loads(raw)
                for side in (0, 1):
                    deck = r['decks'][side]
                    if deck in selected or r['versions'][side] != WORKING or not r['completed'] or r['winner'] in (None, side):
                        continue
                    if not 612000 <= r['seed'] <= 612019:
                        raise ValueError('Replay must use training seeds')
                    config = BatchConfig(**{**stored['config'], 'pairs': tuple(tuple(p) for p in stored['config']['pairs']), 'versions': tuple(stored['config']['versions'])})
                    if not compatible_identity(stored, identity(snapshot, config)):
                        raise ValueError('Saved recipe/rules/AI identity mismatch')
                    selected[deck] = (db, r, side)
    if set(selected) != set(DECKS):
        raise ValueError(f'Missing working-parent loss for {set(DECKS)-set(selected)}')
    for deck in DECKS:
        db, saved, side = selected[deck]
        trace = []
        initial = prepared.start(tuple(saved['decks']), saved['seed'], saved['first'])
        deck_records = tuple({'deck_id': d, 'name': snapshot.deck(d).short_name,
            'version_id': snapshot.deck(d).version_id, 'version': snapshot.deck(d).version,
            'recipe_hash': snapshot.deck(d).recipe_hash, 'printing_hash': printing_hash(initial, i)}
            for i, d in enumerate(saved['decks']))
        history = ReplayHistory(initial, deck_records,
            {'controllers': ('ai', 'ai'), 'policy': 'deck', 'seed': saved['ai_seed']}, WORKING)
        def inspect(before, decision, obs, after, events):
            history.record(before, [(after, decision.selected.action, events)], decision if before.current == side else None)
            if before.current != side:
                return
            e = Heuristic(obs, deck, 'deck')
            kinds = Counter(c.action.kind for c in decision.candidates)
            selected_action = decision.selected.action
            flags = []
            if selected_action.kind == 'end_turn' and kinds['attack']:
                flags.append('end_with_legal_attack')
            if selected_action.kind in ('attack', 'end_turn'):
                for kind in ('attach', 'evolve', 'rare_candy'):
                    if kinds[kind]:
                        flags.append('ending_with_'+kind)
            public_field = [{'printing': e.definition(p.stack[-1]).id,
                             'hp': e.remaining_hp(p), 'needed': attack_needed(e, p),
                             'energy_types': list(e.types(p)),
                             'threat': apparent_threat(e, p), 'active': p == e.active} for p in e.field]
            trace.append({'step': before.step, 'turn': before.turn, 'phase': before.phase,
                'flags': flags, 'field': public_field, 'decision': decision.document(),
                'events': [asdict(ev) for ev in events]})
        replayed = run_headless(prepared, tuple(saved['decks']), tuple(saved['versions']), saved['seed'], saved['first'],
                                ai_seed=saved['ai_seed'], on_decision=inspect)
        for field in ('state_hash', 'winner', 'completed', 'reason', 'steps', 'first_attack'):
            if replayed[field] != saved[field]:
                raise ValueError(f'Deterministic replay mismatch: {deck}/{field}')
        private = ROOT/f'data/training_runs/s11-g-diagnosis/{deck}.json'
        write(private, {'private_information': True, 'saved_report': saved, 'trace': trace})
        flagged = [t for t in trace if t['flags']]
        output['replays'].append({'deck': deck, 'source_db': db.name, 'id': saved['id'], 'side': side,
            'seed': saved['seed'], 'first': saved['first'], 'versions': saved['versions'],
            'state_hash': saved['state_hash'], 'exact_match': True,
            'first_attack': saved['first_attack'], 'reason': saved['reason'], 'turns': saved['turns'],
            'decisions': len(trace), 'flags': dict(Counter(f for t in flagged for f in t['flags'])),
            'flagged_steps': [t['step'] for t in flagged],
            'private_trace': private.relative_to(ROOT).as_posix()})
        # Three explicit tactical hypotheses; same sampled unknowns in both arms.
        # Rollout opponent is the working heuristic, not the saved Baseline opponent.
        probes = {'water': (35, 'lillie', 712000), 'slowking': (19, 'end_turn', 712001),
                  'rayquaza': (10, 'end_turn', 712002)}
        if deck in probes:
            step, kind, diagnostic_seed = probes[deck]
            position = next(i for i, entry in enumerate(history.path) if entry.decision and history.path[i-1].state.step == step)
            decision = history.path[position].decision
            index = next(i for i, c in enumerate(decision.candidates) if c.action.kind == kind)
            comparison = compare_decision(history, position, index, samples=8, seed=diagnostic_seed,
                step_limit=200, cancelled=lambda: perf_counter()-started > 180)
            write(ROOT/f'data/training_runs/s11-g-diagnosis/{deck}-comparison.json', comparison)
            output['replays'][-1]['comparison'] = {'step': step, 'original': decision.selected.action.kind,
                'source_state_hash': comparison['source_state_hash'],
                'alternative': kind, 'original_score': decision.selected.score,
                'alternative_score': decision.candidates[index].score, 'samples': 8, 'step_limit': 200,
                'diagnostic_seed': diagnostic_seed, 'rollout_both_players': WORKING,
                'summary': comparison['summary']}
        # Compact derived evidence, without card-instance IDs, hands or raw actions.
        relevant = {'water': (22, 35, 67, 77, 92), 'slowking': (19, 38, 49, 77),
                    'lucario': (14, 24, 35, 79, 86, 98), 'rayquaza': (8, 9, 10, 49, 55, 81),
                    'dragapult': (41, 42, 116, 159, 188)}
        output['replays'][-1]['evidence'] = []
        for t in trace:
            if t['step'] not in relevant[deck]:
                continue
            decision = t['decision']
            selected_candidate = decision['candidates'][decision['selected_index']]
            top = sorted(decision['candidates'], key=lambda c: c['score'], reverse=True)[:3]
            output['replays'][-1]['evidence'].append({'step': t['step'], 'turn': t['turn'], 'field': t['field'],
                'selected_kind': selected_candidate['action']['kind'],
                'top': [{'kind': c['action']['kind'], 'score': c['score'], 'factors': c['factors']} for c in top]})
        print('reproduced', deck, 'decisions', len(trace), flush=True)
    output['new_reproduced_games'] = len(selected)
    output['counterfactual_pairs'] = 24
    output['diagnostic_seed_reservation'] = [712000, 712001, 712002]
    output['seconds'] = perf_counter()-started
    write(ROOT/'benchmarks/s11-g-diagnosis-results.json', output)


if __name__ == '__main__':
    if sys.argv[1:] == ['--verify-only']:
        verify_saved()
    elif sys.argv[1:]:
        raise SystemExit('Usage: s11_diagnosis.py [--verify-only]')
    else:
        main()
