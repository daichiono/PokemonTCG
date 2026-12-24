"""Read-only S12 frozen final verification and paired descriptive report.

Step limits are unscored, never draws/losses. No matches, selection tuning or
independent evaluation are performed by this script.
"""
import json
import math
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
from random import Random
from statistics import mean, median

from s12_final import ROOT, BENCH, LOCAL, CANDIDATES, OPPONENTS, PAIRS, prepare, read, batches, snapshot
from s12_atomic import write_json
from poketcgsim.simulation.batch import identity
from poketcgsim.storage.snapshot import content_hash


def quantiles(values):
    if not values:
        return {'n': 0, 'mean': None, 'median': None, 'p95': None, 'max': None}
    values = sorted(values)
    return {'n': len(values), 'mean': mean(values), 'median': median(values),
            'p95': values[max(0, math.ceil(.95 * len(values)) - 1)], 'max': values[-1]}


def score(row):
    r, side = row['report'], row['side']
    if not r['completed']:
        return None
    return .5 if r['winner'] is None else float(r['winner'] == side)


def summary(rows):
    complete = [r for r in rows if score(r) is not None]
    wins = sum(score(r) == 1 for r in complete)
    losses = sum(score(r) == 0 for r in complete)
    draws = len(complete) - wins - losses
    return {'allocated_views': len(rows), 'completed_views': len(complete),
            'wins': wins, 'losses': losses, 'draws': draws,
            'incomplete': len(rows) - len(complete),
            'win_rate': wins / len(complete) if complete else None,
            'score_rate': (wins + .5 * draws) / len(complete) if complete else None,
            'score_bounds_unresolved_incomplete': [(wins + .5 * draws) / len(rows),
                (wins + .5 * draws + len(rows) - len(complete)) / len(rows)] if rows else None}


def by_key(rows, key):
    groups = defaultdict(list)
    for row in rows:
        groups[str(key(row))].append(row)
    return {name: summary(group) for name, group in sorted(groups.items())}


def condition(row):
    r = row['report']
    return row['opponent'], tuple(r['decks']), r['seed'], row['side'], r['first']


def seed_score_interval(rows):
    clusters = defaultdict(list)
    for row in rows:
        if score(row) is not None:
            clusters[row['report']['seed']].append(score(row))
    values = [mean(v) for _, v in sorted(clusters.items())]
    if len(values) < 2:
        return None
    rng = Random(91217)
    samples = sorted(mean(rng.choices(values, k=len(values))) for _ in range(2000))
    return [samples[49], samples[1949]]


def paired(left, right):
    a, b = {condition(r): r for r in left}, {condition(r): r for r in right}
    assert len(a) == len(left) and len(b) == len(right) and a.keys() == b.keys()
    clusters = defaultdict(list); low = []; high = []; omitted = 0
    for key in sorted(a):
        x, y = score(a[key]), score(b[key])
        low.append((0 if x is None else x) - (1 if y is None else y))
        high.append((1 if x is None else x) - (0 if y is None else y))
        if x is None or y is None:
            omitted += 1
        else:
            clusters[key[2]].append(x - y)
    seed_values = [mean(v) for _, v in sorted(clusters.items())]
    rng = Random(91217)
    bootstrap = sorted(mean(rng.choices(seed_values, k=len(seed_values))) for _ in range(2000)) if len(seed_values) >= 2 else []
    return {'matched_allocated_views': len(a), 'jointly_completed_views': len(a) - omitted,
            'unscored_pairs': omitted, 'seed_blocks': len(seed_values),
            'complete_case_delta_pt': 100 * mean(seed_values) if seed_values else None,
            'complete_case_seed_95pct_pt': [100 * bootstrap[49], 100 * bootstrap[1949]] if bootstrap else None,
            'full_frozen_conditions_unresolved_delta_bounds_pt': [100 * mean(low), 100 * mean(high)],
            'scope': 'paired independent 24 seed blocks; primary F-C; secondary comparisons unadjusted; no formal promotion'}


def speed_report(plan, snap):
    stages = {}; checks = []
    ledger = read(LOCAL / 'operations.json')
    for workers in (1,2,4):
        stage = 'speed'+str(workers); reports = {}
        seconds = sum(x['seconds'] for x in ledger['sessions'] if x['stage']==stage)
        for name, config in batches(stage, plan):
            path = LOCAL / stage / (name+'.sqlite3')
            with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
                assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
                meta = {k:json.loads(v) for k,v in db.execute('select key,value from meta')}
                assert meta['status']=='finished' and content_hash(meta['identity'])==content_hash(identity(snap,config))
                rows = db.execute('select id,report from results order by id').fetchall()
                assert [r[0] for r in rows]==list(range(config.total))
                for index,raw in rows:
                    report=json.loads(raw); _,decks,seed,first=config.job(index)
                    assert (report['decks'],report['seed'],report['first'],report['versions'])==(list(decks),seed,first,list(config.versions))
                    assert report['completed'] and report['error'] is None
                    reports[name,index]=report
            checks.append({'stage':stage,'batch':name,'sha256':sha256(path.read_bytes()).hexdigest()})
        assert len(reports)==480
        stages[workers]={'reports':reports,'seconds':seconds}
    baseline=stages[1]['reports']; agreement={}
    for w in (2,4):
        other=stages[w]['reports']
        changed=[{'batch':key[0],'id':key[1], 'hash_1':baseline[key]['state_hash'],'hash_other':other[key]['state_hash'],
                  'winner_1':baseline[key]['winner'],'winner_other':other[key]['winner']} for key in baseline if baseline[key]['state_hash']!=other[key]['state_hash']]
        fkeys=[key for key in baseline if 'F' in key[0].split('__')]
        stopkeys=[key for key in baseline if any(r['diagnostics'][side].get('time_stop',0)>0 for r in (baseline[key],other[key]) for side in (0,1))]
        agreement[str(w)]={'conditions':480,'terminal_hash_equal':480-len(changed),
                          'outcome_equal':sum(baseline[k]['winner']==other[k]['winner'] for k in baseline),
                          'F_conditions':len(fkeys),'F_terminal_hash_equal':sum(baseline[k]['state_hash']==other[k]['state_hash'] for k in fkeys),
                          'real_time_stop_conditions':len(stopkeys),'real_time_stop_terminal_hash_equal':sum(baseline[k]['state_hash']==other[k]['state_hash'] for k in stopkeys),
                          'differences':changed}
    return {'same_conditions_per_worker_run':480,'seed':3344000,'strength_analysis_includes_speed_runs':False,
            'workers':{str(w):{'session_seconds':v['seconds'],'games_per_minute':480*60/v['seconds'],
                'time_stop_calls':sum(d.get('time_stop',0) for r in v['reports'].values() for d in r['diagnostics']),
                'estimated_seconds':{str(n):v['seconds']*n/480 for n in (100,1000,10000)},
                'includes_startup_and_checkpoint_overhead':True} for w,v in stages.items()},
            'versus_1_worker':agreement,'DB_verification':checks,
            'scope':'one full 480-condition repetition per worker count; terminal/outcome agreement, not full action-path equality; real 200ms safety unchanged; estimates assume same mix/hardware/load'}


def main():
    plan = prepare(); scope = read(LOCAL / 'final-scope.json'); snap = snapshot()
    assert scope['plan_hash'] == content_hash(plan)
    physical = {}; verification = []
    for name, config in batches('final', plan):
        path = LOCAL / 'final' / (name + '.sqlite3')
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
            assert db.execute('pragma integrity_check').fetchone()[0] == 'ok'
            metadata = {k: json.loads(v) for k, v in db.execute('select key,value from meta')}
            assert content_hash(metadata['identity']) == content_hash(identity(snap, config))
            rows = db.execute('select id,report from results order by id').fetchall()
            assert [index for index, _ in rows] == list(range(config.total))
            for index, raw in rows:
                report = json.loads(raw); _, decks, seed, first = config.job(index)
                assert (report['decks'], report['seed'], report['first'], report['versions']) == (list(decks), seed, first, list(config.versions))
                assert report['ai_seed'] == seed + 1000003 and report['max_nodes'] <= 256
                if not report['completed']:
                    assert report['reason'] == 'step_limit' and report['error'] is None
                physical[name, index] = report
            verification.append({'batch': name, 'allocated': config.total, 'recorded': len(rows),
                                 'stored_status': metadata['status'], 'sha256': sha256(path.read_bytes()).hexdigest()})
    assert len(physical) == scope['physical_games']
    views = defaultdict(list)
    for name, cell in plan['aliases'].items():
        rows = [r for (batch, _), r in physical.items() if batch == name]
        for view in cell['views']:
            for report in rows:
                views[view['candidate']].append({'report': report, 'side': view['side'],
                    'opponent': view['opponent'], 'source_batch': name})
    assert sum(map(len, views.values())) == scope['logical_candidate_views']
    tactical = read(BENCH / 'S12_TACTICAL_AUDIT.json')
    candidates = {}
    for role, rows in views.items():
        assert len(rows) == 240 * scope['seeds']
        timings = []; nonforced = []; diagnostics = Counter()
        for row in rows:
            r, side = row['report'], row['side']
            timings.extend(r['decision_ms'][side]); nonforced.extend(r['nonforced_ms'][side])
            diagnostics.update(r['diagnostics'][side])
        known = [r for r in tactical['results'] if r['role'] == role and r['category'] == 'known_legal_winning_route']
        candidates[role] = {'version': CANDIDATES[role], 'overall': summary(rows),
                            'by_opponent': by_key(rows, lambda r: r['opponent']),
                            'by_deck': by_key(rows, lambda r: r['report']['decks'][r['side']]),
                            'by_matchup': by_key(rows, lambda r: '/'.join(r['report']['decks'])),
                            'by_start_order': by_key(rows, lambda r: 'first' if r['report']['first'] == r['side'] else 'second'),
                            'by_seed': by_key(rows, lambda r: r['report']['seed']),
                            'decision_ms': quantiles(timings), 'nonforced_ms': quantiles(nonforced),
                            'diagnostics': dict(diagnostics),
                            'trigger_rate_all_decisions': diagnostics['triggered'] / diagnostics['decisions'],
                            'time_stop_rate_per_trigger': diagnostics['time_stop'] / diagnostics['triggered'] if diagnostics['triggered'] else None,
                            'fallback_rate': None,
                            'mean_whole_game_seconds_in_common_opponent_mix': mean(r['report']['seconds'] for r in rows),
                            'no_ordinary_attack_operation_fraction': mean(r['report']['first_attack'][r['side']] is None for r in rows),
                            'mean_first_ordinary_attack_global_turn_when_present': mean(vals) if (vals := [r['report']['first_attack'][r['side']] for r in rows if r['report']['first_attack'][r['side']] is not None]) else None,
                            'first_direct_attack_damage_global_turn_when_present': quantiles([r['report']['first_direct_attack_damage'][r['side']] for r in rows if r['report']['first_direct_attack_damage'][r['side']] is not None]),
                            'first_evolution_global_turn_when_present': quantiles([r['report']['first_evolution'][r['side']] for r in rows if r['report']['first_evolution'][r['side']] is not None]),
                            'mulligan_fraction': mean(r['report']['mulligans'][r['side']] > 0 for r in rows),
                            'mean_mulligan_count': mean(r['report']['mulligans'][r['side']] for r in rows),
                            'known_synthetic_wins': {'won': sum(r['won'] for r in known), 'cases': len(known)},
                            'versus_A_same_opponent_conditions': paired(rows, views['A'])}
    for role in OPPONENTS:
        own = candidates[role]['by_opponent'][role]
        assert own['wins'] == own['losses']
        for opponent in OPPONENTS:
            a = candidates[role]['by_opponent'][opponent]
            b = candidates[opponent]['by_opponent'][role]
            assert (a['wins'], a['losses'], a['draws'], a['incomplete']) == (b['losses'], b['wins'], b['draws'], b['incomplete'])
    additional = {}
    for candidate, control in (('C', 'B'), ('F', 'C')):
        comparison = paired(views[candidate], views[control])
        a = {condition(r): r for r in views[candidate]}
        b = {condition(r): r for r in views[control]}
        comparison['terminal_state_hash_agreement'] = sum(a[k]['report']['state_hash'] == b[k]['report']['state_hash'] for k in a)
        comparison['terminal_state_hash_conditions'] = len(a)
        additional[candidate + '_minus_' + control] = comparison
    ledger = read(LOCAL / 'operations.json')
    assert ledger['active'] is False
    stage_seconds = sum(s['seconds'] for s in ledger['sessions'] if s['stage'] == 'final')
    telemetry = [json.loads(line) for line in (LOCAL / 'telemetry.jsonl').read_text(encoding='utf-8').splitlines()]
    screen_samples = [r for r in telemetry if r['stage'] == 'final']
    completed_physical = [r for r in physical.values() if r['completed']]
    per_minute = len(completed_physical) * 60 / stage_seconds
    result = {'schema': 's12-final-results-1', 'status': 'independent_final_all_frozen_jobs_recorded',
              'plan_hash': content_hash(plan), 'scope': scope,
              'physical_allocated_and_recorded_games': len(physical),
              'physical_completed_games': len(completed_physical),
              'physical_draws': sum(r['winner'] is None for r in completed_physical),
              'physical_incomplete': len(physical) - len(completed_physical),
              'physical_errors': sum(r['error'] is not None for r in physical.values()),
              'logical_candidate_views': sum(map(len, views.values())), 'candidates': candidates,
              'additional_same_opponent_comparisons': additional,
              'direct_common_opponent_duels': {role + '_vs_' + opponent: {
                    **summary([r for r in views[role] if r['opponent'] == opponent]),
                    'seed_block_score_rate_95pct': seed_score_interval([r for r in views[role] if r['opponent'] == opponent])}
                    for role in CANDIDATES for opponent in OPPONENTS if role != opponent},
              'incomplete_conditions': [{k: r[k] for k in ('id', 'decks', 'versions', 'seed', 'first', 'reason', 'steps', 'turns', 'state_hash')}
                                        for r in physical.values() if not r['completed']],
              'resource': {'overall_budget_seconds': 7200, 'inherited_seconds': 1946.157,
                           'functional_reserved_seconds': 600, 'new_match_sessions_seconds': ledger['seconds'],
                           'cumulative_seconds': 2546.157 + ledger['seconds'], 'final_session_seconds': stage_seconds,
                           'workers': 4,  'memory_limit_mib': 4096, 'priority': 'Below Normal',
                           'cpu_system_percent': quantiles([r['cpu_total_percent'] for r in screen_samples]),
                           'sampled_job_peak_commit_mib': max((r['job_peak_commit_mib'] or 0 for r in telemetry), default=None),
                           'max_worker_peak_rss_mib': max(r['peak_rss_bytes'] for r in physical.values()) / 1024**2,
                           'temperature_c': None},
              'throughput': {'completed_physical_games_per_minute': per_minute,
                             'includes_process_start_stop_overhead': True,
                             'excludes_manual_analysis_and_idle_between_sessions': True,
                             'uncommitted_in_flight_games_at_stops_not_counted_as_saved_games': True,
                             'upper_bound_uncommitted_jobs_recomputed': 3 * sum(s['ack'] != 1 for s in ledger['sessions'] if s['stage'] == 'final'),
                             'estimated_seconds_same_mix_workers_4': {str(n): 60 * n / per_minute for n in (100, 1000, 10000)},
                             'scope': '24 independent-seed final mix; same-workload worker scaling reported separately in stability_speed'},
              'verification': verification, 'new_independent_final_games': len(physical),
               'execution_sessions': ledger['sessions'],
              'sanitized_result_layout': {'order': 'index = SQLite result ID; 30 jobs per seed, pair = pairs[(index//2)%15], first = index%2',
                                          'codes': {'0': 'player0 win', '1': 'player1 win', 'd': 'completed draw', 'u': 'unscored step limit'},
                                          'pairs': PAIRS, 'seed_start': scope['seed_start']},
              'sanitized_result_batches': {name: {'versions': cell['versions'],
                    'outcomes': ''.join('u' if not physical[name, i]['completed'] else 'd' if physical[name, i]['winner'] is None else str(physical[name, i]['winner'])
                                        for i in range(30 * scope['seeds'])),
                    'state_hashes': [physical[name, i]['state_hash'] for i in range(30 * scope['seeds'])]}
                    for name, cell in plan['aliases'].items()},
              'unmeasured_tactical_indicators': ['effective_non_damage_attack_effect_turn', 'color_specific_energy_shortage',
                    'attack_preparation_loss', 'future_attacker_readiness', 'resource_stall_causality', 'prize_drop_effect',
                    'full_fallback_taxonomy', 'hand_size_trajectory', 'full_side_exchange_attribution'],
              'diagnostic_functional_replays': 0,
              'limitations': ['Fixed 5 recipes only; actual registered newer versions blocked by missing effects/references.',
                              'Seed bootstrap conditional on these recipes/opponents and engine; not human-match calibration.',
                              'Shared AI lineage, self-play dependencies handled by paired seed blocks.',
                              'Secondary deck/matchup and candidate comparisons are unadjusted.',
                              'No equivalence conclusion from a CI containing zero; no official promotion.']}
    result['stability_speed'] = speed_report(plan, snap)
    result['recipe_and_real_card_audit'] = read(BENCH / 'S12_RECIPE_PREFLIGHT.json')
    write_json(BENCH / 'S12_FINAL_RESULTS.json', result)
    latest = read(BENCH / 'S12_CHAMPION_RESULTS.json')
    latest.update(status='independent_final_completed_recommendation_pending', independent_final=result,
                  resources=result['resource'], comparison_results={'stage':'independent_final', 'file':'S12_FINAL_RESULTS.json'},
                  confidence_intervals={'stage':'independent_final', 'seed_blocks':24, 'file':'S12_FINAL_RESULTS.json'},
                  throughput=result['stability_speed'], official_ai_changed=False)
    write_json(BENCH / 'S12_CHAMPION_RESULTS.json', latest)
    print('PHYSICAL', len(physical), 'completed', len(completed_physical), 'incomplete', result['physical_incomplete'], flush=True)
    for role in CANDIDATES:
        r = candidates[role]; o = r['overall']; diff = r['versus_A_same_opponent_conditions']
        print(role, o['wins'], o['losses'], o['draws'], 'unscored', o['incomplete'],
              'score', round(100 * o['score_rate'], 3), 'delta', round(diff['complete_case_delta_pt'], 3),
              'CI', diff['complete_case_seed_95pct_pt'], 'ms', round(r['decision_ms']['mean'], 3), round(r['decision_ms']['p95'], 3), flush=True)


if __name__ == '__main__':
    main()
