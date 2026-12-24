"""Read-only condition/source/mask audit and seed-block comparisons."""
from collections import Counter
from contextlib import closing
from itertools import product
from statistics import mean,median
import json,sqlite3
from hashlib import sha256
from dataclasses import asdict
from pathlib import Path
from s11_deck_study import ROOT,BENCH,LOCAL,PAIRS,read,prepare,snapshot
from s11_ablation_analysis import summarize,comparison,tactical_summary,strata,ci,won
from poketcgsim.storage.snapshot import content_hash
from poketcgsim.simulation.batch import BatchConfig,identity,compatible_identity
from poketcgsim.agents.optimize import write_json

def records(phase,duel):
    rows=[]
    for placement in (0,1):
        roles=tuple(duel) if placement==0 else tuple(reversed(duel))
        with closing(sqlite3.connect((LOCAL/phase/f'{duel}-p{placement}.ptcgbatch.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)) as db:
            rows +=[{**json.loads(raw),'roles':roles,'placement':placement} for raw, in db.execute('select report from results order by id')]
    return rows

def cohort(rows,role):
    return [{**r,'side':r['roles'].index(role),'opponent':r['versions'][1-r['roles'].index(role)],
        'tactical':r['measurements'][r['roles'].index(role)]} for r in rows if role in r['roles']]

def quantiles(values):
    return {'n':len(values),'mean':mean(values) if values else None,'median':median(values) if values else None,
        'p95':sorted(values)[min(len(values)-1,int(.95*len(values)))] if values else None,'max':max(values) if values else None}

def selective_summary(rows):
    counts=Counter();reasons=Counter();triggers=Counter();times=[];examples=[];maximum=0
    for row in rows:
        m=row['tactical']['selective'];counts.update(m['counts']);reasons.update(m['reasons']);triggers.update(m['triggers']);times+=m['times'];examples+=m['examples']
        maximum=max(maximum,m['counts'].get('max_nodes',0))
    counts.pop('max_nodes',None)
    def rate(n,d):return n/d if d else None
    timings={'all':quantiles([x['ms'] for x in times])}
    for key in ('triggered','forced'):
        for value in (True,False):timings[key+'_'+str(value)]=quantiles([x['ms'] for x in times if x[key]==value])
    return {'counts':dict(counts),'reasons':dict(reasons),'triggers':dict(triggers),'max_nodes_per_decision':maximum,
        'trigger_rate':rate(counts['triggered'],counts['decisions']),'alternative_rate_per_trigger':rate(counts['alternative_found'],counts['triggered']),
        'approval_rate':rate(counts['approved'],counts['decisions']),'override_rate':rate(counts['overridden'],counts['decisions']),
        'incomparable_rate_per_trigger':rate(counts['incomparable'],counts['triggered']),
        'uncertain_route_count':counts['uncertain_routes'],
        'uncertainty_rejection_rate_per_trigger':rate(counts['uncertainty_rejected'],counts['triggered']),
        'uncertainty_denial_scope':'B continuation stopped by unknown information; count excludes clock/node aborts before diagnostic completion and may therefore undercount uncertainty encountered',
        'actual_goal_rate':rate(counts['actual_goal_achieved'],counts['overridden']),
        'expired_episode_rate':rate(counts['episode_expired'],counts['overridden']),
        'return_B_rate':rate(counts['returned_to_B'],counts['overridden']),
        'timing_ms':timings,'examples':examples[:12]}

def deck_summary(rows):
    counts=Counter();kinds=Counter()
    for row in rows:
        d=row['tactical']['deck_planner'];counts.update(d['counts']);kinds.update(d['plan_kinds'])
    return {'counts':dict(counts),'plan_kinds':dict(kinds),'scope':'generated prerequisite descriptors, not achieved goals; conditional prefix is never a win'}


def report():
    plan=prepare();scope=read(LOCAL/'comparison-scope.json');state=read(LOCAL/'study-state.json');ledger=read(LOCAL/'operations.json')
    assert state['status']=='finished' and not ledger['active'] and ledger['seconds']<=3600
    assert scope['plan_identity']==state['identity']==content_hash(plan)
    assert scope['count'] in (8,4,2) and scope['start']==1844000
    phases={};dbs=0;games=0;outcomes=Counter();digest=sha256();snap=snapshot()
    for phase,split in [('shadow',plan['shadow']),('pilot',plan['pilot']),('comparison',scope)]:
        datasets={}
        for duel in (('SA',) if phase=='shadow' else ('PA','EA','EP')):
            rows=records(phase,duel);datasets[duel]=rows;expected=set(product(PAIRS,range(split['start'],split['start']+split['count']),(0,1),(0,1)))
            cells=[(tuple(r['decks']),r['seed'],r['first'],r['placement']) for r in rows];assert len(cells)==len(expected) and set(cells)==expected
            for r in rows:
                assert tuple(r['versions'])==tuple(plan['versions'][k] for k in r['roles']) and r['ai_seed']==r['seed']+1000003
                for meter in r['measurements']:
                    assert meter['selective']['counts'].get('max_nodes',0)<=256
                outcomes['draws']+=r['completed'] and r['winner'] is None;outcomes['incomplete']+=not r['completed'];outcomes['errors']+=r['reason']=='error'
                digest.update(json.dumps([phase,duel,r['placement'],r['id'],r['state_hash'],r['winner']],separators=(',',':')).encode())
            games+=len(rows)
            for placement in (0,1):
                roles=tuple(duel) if placement==0 else tuple(reversed(duel));cfg=BatchConfig(30*split['count'],PAIRS,tuple(plan['versions'][r] for r in roles),split['start'],timeout_seconds=120)
                with closing(sqlite3.connect((LOCAL/phase/f'{duel}-p{placement}.ptcgbatch.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)) as db:
                    meta={k:json.loads(v) for k,v in db.execute('select key,value from meta')}
                    assert db.execute('pragma quick_check').fetchone()[0]=='ok'
                    assert compatible_identity(meta['identity'],identity(snap,cfg)) and meta['j2_plan']==content_hash(plan)
                    assert {r[0] for r in db.execute('select id from results')}==set(range(cfg.total))
                dbs+=1
        phase_roles='S' if phase=='shadow' else 'PE'
        section={'duels':{d:{r:summarize(cohort(v,r)) for r in d} for d,v in datasets.items()},
            'roles':{role:{'summary':summarize(rows),'tactical':tactical_summary(rows),'selective':selective_summary(rows),'deck_planner':deck_summary(rows),
                'by_deck':{k[5:]:{'summary':summarize(v),'tactical':tactical_summary(v),'selective':selective_summary(v),'deck_planner':deck_summary(v)} for k,v in strata(rows).items() if k.startswith('deck:')}}
                for role in phase_roles for rows in [cohort([r for ds in datasets.values() for r in ds],role)]}}
        if phase!='shadow':
            section['common_A']={r:comparison(cohort(datasets[r+'A'],r),cohort(datasets['PA'],'P')) for r in 'E'}
            section['common_A_tactical']={r:tactical_summary(cohort(datasets[r+'A'],r)) for r in 'PE'}
            key=lambda row:(tuple(row['decks']),row['seed'],row['first'],row['placement'])
            outcome=lambda row:'draw' if row['winner'] is None else 'win' if row['winner']==row['side'] else 'loss'
            base={key(row):row for row in cohort(datasets['PA'],'P')}
            section['paired_outcome_changes']=[{'decks':row['decks'],'seed':row['seed'],'first':row['first'],'placement':row['placement'],
                'P':outcome(base[key(row)]),'E':outcome(row)} for row in cohort(datasets['EA'],'E') if outcome(base[key(row)])!=outcome(row)]
            section['direct_parent']={}
            for role in 'E':
                rows=cohort(datasets[role+'P'],role);blocks={seed:[] for seed in range(split['start'],split['start']+split['count'])}
                for r in rows:blocks[r['seed']].append(1 if won(r) else -1 if r['winner']==1-r['side'] else 0)
                margins=[mean(v) for v in blocks.values()]
                section['direct_parent'][role]={'summary':summarize(rows),'net_win_margin':mean(margins),'net_win_margin_95':ci(margins)}
        phases[phase]=section
    assert not outcomes['incomplete'] and not outcomes['errors'] and dbs==14 and games==120+360+180*scope['count']
    samples=[json.loads(s) for s in (LOCAL/'telemetry.jsonl').read_text(encoding='utf-8').splitlines()]
    resources={'seconds':ledger['seconds'],'sessions':ledger['sessions'],'cpu_mean':mean(s['cpu_total_percent'] for s in samples),
        'cpu_max':max(s['cpu_total_percent'] for s in samples),'job_peak_mib':max(s['job_peak_commit_mib'] or 0 for s in samples),
        'minimum_available_mib':min(s['system_available_mib'] for s in samples),'temperature_c':None}
    performance={}
    for role in 'E':
        stats=phases['comparison']['common_A'][role]['all'];diagnostics=phases['comparison']['roles'][role]['selective']
        low=stats['delta_95_seed_bootstrap'][0]
        performance[role]={'same_A_win_rate_delta':stats['delta'],'interval_95':stats['delta_95_seed_bootstrap'],
            'noninferiority_margin':-.03,'supports_noninferiority':low>=-.03,'supports_improvement':low>0,
            'trigger_rate_target_met':diagnostics['trigger_rate']<=.10,
            'mean_10ms_target_met':diagnostics['timing_ms']['all']['mean']<=10,
            'p95_100ms_target_met':diagnostics['timing_ms']['all']['p95']<=100,
            'per_deck_review_required':True,'formal_adoption':False}
    results={'schema':'s11-j2-results-1','status':'finished','plan':plan,'scope':scope,'phases':phases,'resources':resources,
        'total_games':games,'outcomes':dict(outcomes),'verification':{'all_checks_passed':True,'dbs':dbs,'new_games':0,
            'outcome_digest':digest.hexdigest(),'balanced_cells':True,'source_recipe_profile_pins':True,'node_bounds':True,'scope_frozen_before_comparison':True},
        'performance':performance,
        'cases':read(BENCH/'s11-j2-cases.json'),
        'compatibility_verification':read(BENCH/'s11-j2-compatibility-verification.json'),
        'analysis_source_sha256':sha256(Path(__file__).read_bytes()).hexdigest(),'formal_adoption':False,'J3_started':False,
        'role_labels':{'P':'frozen J1B D1','E':'J2 deck planner','S':'J2 shadow'},
        'recommendation':{'mass_play_research_default':'P','formal_AI':'s6-heuristic-2','J3_started':False,
            'rationale':'only one outcome change vs common A; J2 mean/p95/trigger targets missed; review functionality separately from speed/strength'},
        'statistics':'paired seed-block bootstrap 2000, descriptive unadjusted intervals; predeclared noninferiority margin -3 percentage points'}
    write_json(BENCH/'S11_DECK_TACTICAL_RESULTS.json',results)
    print(json.dumps({'games':games,'common_A':{k:v['all'] for k,v in phases['comparison']['common_A'].items()},'resources':resources},ensure_ascii=False))

if __name__=='__main__':report()
