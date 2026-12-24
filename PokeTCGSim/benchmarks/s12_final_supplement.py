"""Read-only supplementary metrics; never executes matches or changes policy.

Win-only intervals match the existing promotion metric. The primary F-C score
analysis remains in the frozen report. Promotion gates with no final Baseline
control remain unassessed, never replaced or relaxed.
"""
import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
from random import Random
from statistics import mean

from s12_final import ROOT, BENCH, LOCAL, CANDIDATES, prepare, read, batches, snapshot
from s12_final_report import summary, score, condition, seed_score_interval
from s12_atomic import write_json


def interval(values):
    rng = Random(91217)
    boot = sorted(mean(rng.choices(values, k=len(values))) for _ in range(2000))
    return [100*boot[49],100*boot[1949]]


def win_pair(left, right):
    a = {condition(r):r for r in left}; b = {condition(r):r for r in right}
    assert len(a)==len(left) and len(b)==len(right) and a.keys()==b.keys()
    clusters = defaultdict(list)
    for key in a:
        x,y=score(a[key]),score(b[key])
        if x is not None and y is not None:
            clusters[key[2]].append(int(x==1)-int(y==1))
    vals=[mean(v) for _,v in sorted(clusters.items())]
    return {'win_rate_delta_pt':100*mean(vals),'paired_seed_win_rate_95pct_pt':interval(vals),
            'seed_blocks':len(vals),'jointly_completed_views':sum(map(len,clusters.values())),
            'draws': 'zero wins, not half credit; different from score-rate primary analysis'}


def main():
    plan=prepare(); result=read(BENCH/'S12_FINAL_RESULTS.json')
    physical={}; views=defaultdict(list)
    for name,config in batches('final',plan):
        with closing(sqlite3.connect((LOCAL/'final'/(name+'.sqlite3')).resolve().as_uri()+'?mode=ro',uri=True)) as db:
            physical[name]=[json.loads(raw) for raw, in db.execute('select report from results order by id')]
    for name,cell in plan['aliases'].items():
        for view in cell['views']:
            for report in physical[name]:
                views[view['candidate']].append({'report':report,'side':view['side'],'opponent':view['opponent']})
    win_comparisons={r+'_minus_A':win_pair(views[r],views['A']) for r in CANDIDATES}
    win_comparisons['F_minus_C']=win_pair(views['F'],views['C'])
    real=[]
    for human in result['recipe_and_real_card_audit']['real_card']['fixed_input_both_versions_first_known']:
        a,b=human['deck_a_id'],human['deck_b_id']; entry={'human_condition':human,'simulation':{}}
        for role in ('C','F'):
            rows=[]
            for report in physical[role+'__'+role]:
                if set(report['decks'])!={a,b}:
                    continue
                side=report['decks'].index(a)
                if (report['first']==side)!=(human['first_side']=='A'):
                    continue
                rows.append({'report':report,'side':side,'opponent':role})
            assert len(rows)==24
            entry['simulation'][role]={'AI_both_players':CANDIDATES[role],**summary(rows),
                                        'score_rate_seed_95pct':seed_score_interval(rows)}
        real.append(entry)
    tactics={}
    for role in CANDIDATES:
        tactics[role]={}
        for deck in ('water','slowking','lucario','rayquaza','dragapult'):
            rows=[r for r in views[role] if r['report']['decks'][r['side']]==deck]
            def values(field):
                return [r['report'][field][r['side']] for r in rows]
            tactics[role][deck]={'views':len(rows),
                'mulligan_fraction':mean(x>0 for x in values('mulligans')),
                'mean_mulligans':mean(values('mulligans')),
                **{field:{'observed':sum(v is not None for v in values(field)),
                          'not_observed_fraction':mean(v is None for v in values(field)),
                          'mean_global_turn_when_observed':mean(v for v in values(field) if v is not None) if any(v is not None for v in values(field)) else None}
                   for field in ('first_evolution','first_attack','first_direct_attack_damage')}}
    screening=read(BENCH/'S12_SCREENING_RESULTS.json')
    gates={}
    for role in ('B','C','F'):
        own=result['candidates'][role]; control=result['candidates']['A']
        gates[role]={'all_final_frozen_conditions_complete':all(r['completed'] for rows in physical.values() for r in rows),
                     'screening_same_opponents_improved':screening['candidates'][role]['overall']['win_rate']>screening['candidates']['A']['overall']['win_rate'],
                     'final_win_rate_interval_above_zero':win_comparisons[role+'_minus_A']['paired_seed_win_rate_95pct_pt'][0]>0,
                     'beats_current_direct_win_rate':own['by_opponent']['A']['win_rate']>.5,
                     'baseline_not_regressed':None,
                     'no_large_deck_regression':min(own['by_deck'][d]['win_rate']-control['by_deck'][d]['win_rate'] for d in own['by_deck'])>=-.10,
                     'official_eligible':False,
                     'reason':'independent Baseline control unavailable; no automatic promotion; screening is exploratory, not original optimizer validation split'}
    out={'schema':'s12-final-supplement-1','win_rate_comparisons':win_comparisons,
         'tactical_by_deck':tactics,'real_card_reference_comparison':real,
         'real_card_scope':'same recipe versions and first order only; both simulated sides use C or F; human skill/ruleset/date uncontrolled; n=1 human game per row, no calibration test',
         'existing_official_promotion_gates':gates,
         'construction_version_comparison':'not performed: two real saved version pairs blocked by unsupported effects; no claims about AI construction sensitivity',
         'analysis_source_sha256':sha256(__import__('pathlib').Path(__file__).read_bytes()).hexdigest()}
    write_json(BENCH/'S12_FINAL_SUPPLEMENT.json',out)
    latest=read(BENCH/'S12_CHAMPION_RESULTS.json'); latest['independent_final_supplement']=out
    write_json(BENCH/'S12_CHAMPION_RESULTS.json',latest)
    print(json.dumps({'win_rate_comparisons':win_comparisons,'gates':gates}))


if __name__=='__main__':
    main()
