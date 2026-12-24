"""Offline paired-seed comparison and actual goal-episode reporting."""
from collections import Counter,defaultdict
from contextlib import closing
from dataclasses import asdict
from hashlib import sha256
from itertools import product
import json
from statistics import mean,median
import sqlite3

from poketcgsim.agents.optimize import write_json
from poketcgsim.simulation.batch import BatchConfig,identity,compatible_identity
from poketcgsim.storage.snapshot import content_hash
from s11_ablation_analysis import summarize,comparison,tactical_summary,strata,ci,won
from s11_planner_study import ROOT,BENCH,LOCAL,PLAN,PAIRS,DECKS,prepare,read,snapshot


def records(phase,duel):
    result=[]
    for placement in (0,1):
        roles=tuple(duel) if placement==0 else tuple(reversed(duel))
        path=LOCAL/phase/f'{duel}-p{placement}.ptcgbatch.sqlite3'
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            result.extend({**json.loads(raw),'roles':roles,'placement':placement} for (raw,) in db.execute('select report from results order by id'))
    return result


def cohort(rows,role):
    result=[]
    for r in rows:
        if role not in r['roles']: continue
        side=r['roles'].index(role)
        result.append({**r,'side':side,'opponent':r['versions'][1-side],'tactical':r['measurements'][side]})
    return result


def planning_summary(rows):
    counts=Counter(); selected=Counter(); started=Counter(); success=Counter(); assisted=Counter(); failures=Counter()
    timings=[]; actions=[]; maximum=0
    for r in rows:
        p=r['tactical']['planner']; counts.update(p['counts']); selected.update(p['selected_goals'])
        started.update(p['started_episodes']); success.update(p['planner_only_success']); assisted.update(p['fallback_assisted_success'])
        failures.update(p['fallback_reasons']); timings+=p['decision_ms']; actions+=p['successful_action_counts']
        maximum=max(maximum,p['counts'].get('max_nodes',0))
    def rate(n,d): return n/d if d else None
    counts.pop('max_nodes',None)  # Per-game maxima must not be summed as a maximum.
    return {'counts':dict(counts),'selected_goals':dict(selected),'started_episodes':dict(started),
        'planner_only_success':dict(success),'fallback_assisted_success':dict(assisted),
        'by_goal_actual_rate':{g:{'attempted':n,'planner_only_rate':success[g]/n,'with_fallback_rate':(success[g]+assisted[g])/n} for g,n in started.items()},
        'generated_plan_rate':rate(counts['generated_plans'],counts['search_attempts']),
        'fallback_rate_all_decisions':rate(counts['fallback_decisions'],counts['decisions']),
        'fallback_reasons':dict(failures),'goal_change_rate':rate(counts['goal_changes'],counts['decisions']),
        'plan_change_rate':rate(counts['plan_changes'],counts['decisions']),
        'mean_successful_actions':mean(actions) if actions else None,'max_nodes_per_decision':maximum,
        'mean_nodes_per_decision':rate(counts['nodes'],counts['decisions']),
        'decision_ms':{'n':len(timings),'mean':mean(timings) if timings else None,'median':median(timings) if timings else None,
            'p95':sorted(timings)[min(len(timings)-1,int(.95*len(timings)))] if timings else None,'max':max(timings) if timings else None},
        'main_attack_established_rate':sum(r['tactical']['planner']['main_attack_established'] for r in rows)/len(rows),
        'low_value_goals':{g:selected[g] for g in ('IMPROVE_HAND','END_TURN_SAFELY')},
        'scope':'actual observed predicates; model-only completion excluded; counts/rates include explicitly labelled estimates'}


def report():
    plan=prepare(); state=read(LOCAL/'study-state.json'); ledger=read(LOCAL/'operations.json')
    if state['status']!='finished' or ledger['active'] or ledger['seconds']>3600: raise ValueError('Study not finished or resource bound invalid')
    if state['identity']!=content_hash(plan): raise ValueError('Checkpoint plan differs')
    scope=read(LOCAL/'comparison-scope.json')
    if scope['plan_identity']!=content_hash(plan): raise ValueError('Final scope differs from freeze')
    if scope['count'] not in plan['comparison']['performance_only_scope_options'] or scope['start']!=plan['comparison']['start']:
        raise ValueError('Independent seed scope outside predeclared choices')
    summaries={}; digest=sha256(); games=0; outcomes=Counter(); dbs=0
    snap=snapshot()
    for phase,split in [('pilot',plan['pilot']),('comparison',scope)]:
        datasets={}
        for duel in ('AB','AC','BC'):
            rows=records(phase,duel); datasets[duel]=rows
            expected=set(product(PAIRS,range(split['start'],split['start']+split['count']),(0,1),(0,1)))
            cells=[(tuple(r['decks']),r['seed'],r['first'],r['placement']) for r in rows]
            if len(cells)!=len(expected) or set(cells)!=expected: raise ValueError('Unequal/missing/repeated condition cells')
            for r in rows:
                expected_versions=tuple(plan['versions'][k] for k in r['roles'])
                if tuple(r['versions'])!=expected_versions or r['ai_seed']!=r['seed']+1000003: raise ValueError('Wrong AI or seed')
                for measurement in r['measurements']:
                    if measurement['planner']['counts'].get('max_nodes',0)>plan['config']['steps']: raise ValueError('Planner node bound exceeded')
                outcomes['incomplete']+=not r['completed']; outcomes['draws']+=r['completed'] and r['winner'] is None; outcomes['errors']+=r['reason']=='error'
                digest.update(json.dumps([phase,duel,r['placement'],r['id'],r['state_hash'],r['winner']],separators=(',',':')).encode())
            games+=len(rows)
            for placement in (0,1):
                roles=tuple(duel) if placement==0 else tuple(reversed(duel))
                cfg=BatchConfig(30*split['count'],PAIRS,tuple(plan['versions'][k] for k in roles),split['start'],timeout_seconds=120)
                path=LOCAL/phase/f'{duel}-p{placement}.ptcgbatch.sqlite3'
                with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
                    meta={k:json.loads(v) for k,v in db.execute('select key,value from meta')}
                    if db.execute('pragma quick_check').fetchone()[0]!='ok': raise ValueError('SQLite integrity')
                    if not compatible_identity(meta['identity'],identity(snap,cfg)) or meta['j1_plan']!=content_hash(plan): raise ValueError('Source/recipe/profile pins differ')
                    if {x[0] for x in db.execute('select id from results')}!=set(range(cfg.total)): raise ValueError('Result mask differs')
                dbs+=1
        direct=cohort(datasets['BC'],'C'); blocks=defaultdict(list)
        for r in direct:
            blocks[r['seed']].append(1 if won(r) else -1 if r['completed'] and r['winner']==1-r['side'] else 0)
        margins=[mean(v) for _,v in sorted(blocks.items())]
        common_c=cohort(datasets['AC'],'C'); common_b=cohort(datasets['AB'],'B')
        role_rows={r:cohort([x for values in datasets.values() for x in values],r) for r in 'ABC'}
        summaries[phase]={'duels':{d:{r:summarize(cohort(v,r)) for r in d} for d,v in datasets.items()},
            'C_vs_B_direct':{'summary':summarize(direct),'seed_blocks':len(blocks),'net_win_margin':mean(margins),'net_win_margin_95':ci(margins)},
            'C_vs_B_common_A':comparison(common_c,common_b),
            'common_A_tactical':{role:tactical_summary(rows) for role,rows in [('B',common_b),('C',common_c)]},
            'roles':{role:{'summary':summarize(rows),'tactical':tactical_summary(rows),
                'planning':planning_summary(rows),'by_deck':{k[5:]:{'summary':summarize(v),'tactical':tactical_summary(v),'planning':planning_summary(v)}
                    for k,v in strata(rows).items() if k.startswith('deck:')}} for role,rows in role_rows.items()}}
    if outcomes['incomplete'] or outcomes['errors'] or games>1800 or dbs!=len(list(LOCAL.rglob('*.sqlite3'))): raise ValueError('Unexpected DB/game count or anomalies')
    samples=[json.loads(s) for s in (LOCAL/'telemetry.jsonl').read_text(encoding='utf-8').splitlines()]
    resources={'seconds':ledger['seconds'],'sessions':ledger['sessions'],'cpu_mean':mean(s['cpu_total_percent'] for s in samples),
        'cpu_max':max(s['cpu_total_percent'] for s in samples),'job_peak_mib':max(s['job_peak_commit_mib'] or 0 for s in samples),
        'minimum_available_mib':min(s['system_available_mib'] for s in samples),'temperature_c':None}
    result={'schema':'s11-j1-results-1','status':'finished','plan':plan,'scope':scope,'phases':summaries,
        'total_games':games,'outcomes':dict(outcomes),'resources':resources,
        'verification':{'all_checks_passed':True,'dbs':dbs,'new_games':0,'outcome_digest':digest.hexdigest(),
            'balanced_cells':True,'source_recipe_profile_pins':True,'node_bounds':True,'final_scope_frozen_before_use':True},
        'formal_adoption':False,'j2_started':False,'statistics':'paired seed-block bootstrap 2000; descriptive intervals, no victory-based tuning or reselection'}
    if (BENCH/'s11-j1-cases.json').exists(): result['cases']=read(BENCH/'s11-j1-cases.json')
    if (BENCH/'s11-j1-case-verification.json').exists(): result['case_verification']=read(BENCH/'s11-j1-case-verification.json')
    result['analysis_source_sha256']=sha256((BENCH/'s11_planner_report.py').read_bytes()).hexdigest()
    write_json(BENCH/'S11_TACTICAL_PLANNER_RESULTS.json',result)
    print(json.dumps({'games':games,'direct':summaries['comparison']['C_vs_B_direct'],'common_A':summaries['comparison']['C_vs_B_common_A']['all'],
        'planning':summaries['comparison']['roles']['C']['planning'],'resources':resources},ensure_ascii=False),flush=True)


if __name__=='__main__': report()
