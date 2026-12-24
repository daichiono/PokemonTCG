"""Read-only paired construction-version analysis; no new matches or tuning."""
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
import json
import math
from random import Random
from statistics import mean, median
import sqlite3

from s12_versions import ROOT, BENCH, LOCAL, prepare, batches, snapshot, read, INHERITED, FUNCTIONAL
from s12_atomic import write_json
from poketcgsim.simulation.batch import identity
from poketcgsim.storage.snapshot import content_hash


def quantiles(values):
    values=sorted(values)
    return {'n':len(values),'mean':mean(values) if values else None,'median':median(values) if values else None,
            'p95':values[max(0,math.ceil(.95*len(values))-1)] if values else None,'max':max(values) if values else None}


def score(row,win=False):
    r=row['report']
    if not r['completed']:return None
    if r['winner'] is None:return 0. if win else .5
    return float(r['winner']==row['side'])


def summary(rows):
    values=[score(r) for r in rows if score(r) is not None]
    wins=values.count(1.);losses=values.count(0.);draws=values.count(.5)
    return {'views':len(rows),'completed':len(values),'wins':wins,'losses':losses,'draws':draws,
            'incomplete':len(rows)-len(values),'win_rate':wins/len(values) if values else None,
            'score_rate':mean(values) if values else None}


def key(row):
    return row['opponent'],row['opponent_deck'],row['side'],row['report']['first'],row['report']['seed']


def interval(values):
    if len(values)<2:return None
    rng=Random(91217)
    boot=sorted(mean(rng.choices(values,k=len(values))) for _ in range(2000))
    return [100*boot[49],100*boot[1949]]


def differences(left,right,win=False):
    a={key(r):r for r in left};b={key(r):r for r in right}
    assert len(a)==len(left) and len(b)==len(right) and a.keys()==b.keys()
    result={}
    for k in a:
        x,y=score(a[k],win),score(b[k],win)
        if x is not None and y is not None:result[k]=x-y
    return result


def paired(left,right,win=False):
    vals=differences(left,right,win);clusters=defaultdict(list)
    for k,v in vals.items():clusters[k[-1]].append(v)
    seed_values=[mean(v) for _,v in sorted(clusters.items())]
    return {'allocated_pairs':len(left),'jointly_completed_pairs':len(vals),'unscored_pairs':len(left)-len(vals),
            'seed_blocks':len(seed_values),'delta_pt':100*mean(seed_values) if seed_values else None,
            'seed_95pct_pt':interval(seed_values),'metric':'win_rate' if win else 'score_rate'}


def read_stage(stage,plan):
    physical={};checks=[]
    for name,config in batches(stage,plan):
        path=LOCAL/stage/(name+'.sqlite3')
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
            assert db.execute('pragma integrity_check').fetchone()[0]=='ok'
            meta={k:json.loads(v) for k,v in db.execute('select key,value from meta')}
            assert content_hash(meta['identity'])==content_hash(identity(snapshot(),config))
            assert meta['status']=='finished'
            rows=db.execute('select id,report from results order by id').fetchall()
            assert [r[0] for r in rows]==list(range(config.total))
            for index,raw in rows:
                r=json.loads(raw);_,pair,seed,first=config.job(index)
                assert (r['decks'],r['seed'],r['first'],r['versions'])==(list(pair),seed,first,list(config.versions))
                assert r['ai_seed']==seed+1000003 and r['max_nodes']<=256
                physical[name,index]=r
        checks.append({'stage':stage,'batch':name,'rows':len(rows),'sha256':sha256(path.read_bytes()).hexdigest()})
    return physical,checks


def main():
    plan=prepare();scope=read(LOCAL/'version-scope.json')
    assert scope['plan_hash']==content_hash(plan)
    physical,verification=read_stage('compare',plan);pilot,pilot_checks=read_stage('pilot',plan)
    assert len(physical)==6912 and len(pilot)==288
    views=defaultdict(list)
    for name,cell in plan['aliases'].items():
        reports=[r for (batch,_),r in physical.items() if batch==name]
        for view in cell['views']:
            for report in reports:
                if report['decks']==view['pair']:
                    views[view['focal_version'],view['candidate']].append({**view,'report':report})
    assert sum(map(len,views.values()))==7680
    groups={}
    for (version,role),rows in views.items():
        assert len(rows)==960
        assert sum(r['report']['first']==r['side'] for r in rows)==480
        diagnostics=Counter();timings=[];nonforced=[]
        for row in rows:
            diagnostics.update(row['report']['diagnostics'][row['side']])
            timings.extend(row['report']['decision_ms'][row['side']]);nonforced.extend(row['report']['nonforced_ms'][row['side']])
        metrics={}
        for field in ('first_evolution','first_attack','first_direct_attack_damage'):
            values=[r['report'][field][r['side']] for r in rows]
            metrics[field]={'not_observed_fraction':mean(v is None for v in values),'global_turn_when_observed':quantiles([v for v in values if v is not None])}
        def by(fn):
            keys=sorted({fn(r) for r in rows})
            return {k:summary([r for r in rows if fn(r)==k]) for k in keys}
        groups[version+'__'+role]={'version':version,'AI_role':role,'AI_version':plan['versions'][role],
                'overall':summary(rows),'by_opponent_recipe':by(lambda r:r['opponent_deck']),
                'by_opponent_AI':by(lambda r:r['opponent']),
                'by_start_order':by(lambda r:'first' if r['report']['first']==r['side'] else 'second'),
                'by_placement':by(lambda r:str(r['side'])),'by_seed':by(lambda r:str(r['report']['seed'])),
                'decision_ms':quantiles(timings),'nonforced_ms':quantiles(nonforced),'diagnostics':dict(diagnostics),
                'mulligan_fraction':mean(r['report']['mulligans'][r['side']]>0 for r in rows),
                'mean_mulligans':mean(r['report']['mulligans'][r['side']] for r in rows),'tactical':metrics,
                'new_card_usage':{'gilly_casts':diagnostics['kind_gilly'],'gilly_cards_retrieved':diagnostics['gilly_retrieved'],
                                  'gilly_finished_empty':diagnostics['gilly_finished_empty'],'gilly_generic_base_only_actions':diagnostics['gilly_generic_base_only'],
                                  'belt_attached':diagnostics['belt_attached'],'belt_attached_active':diagnostics['belt_attached_active'],
                                  'attacks_with_belt':diagnostics['attacks_with_belt']}}
    comparisons={};interactions={}
    for family,old,new in (('water','water-v1.0','water-v1.1'),('lucario','lucario-v2.1','lucario-v2.2')):
        for role in ('C','F'):
            left,right=views[new,role],views[old,role]
            by={}
            for opponent in plan['opponent_recipes']:
                a=[r for r in left if r['opponent_deck']==opponent];b=[r for r in right if r['opponent_deck']==opponent]
                by[opponent]={'score_difference':paired(a,b),'win_difference':paired(a,b,True)}
            comparisons[family+'__'+role]={'old_version':old,'new_version':new,'score_difference':paired(left,right),
                                          'win_difference':paired(left,right,True),'by_opponent_recipe':by}
        f=differences(views[new,'F'],views[old,'F']);c=differences(views[new,'C'],views[old,'C'])
        assert f.keys()==c.keys()
        clusters=defaultdict(list)
        for k in f:clusters[k[-1]].append(f[k]-c[k])
        values=[mean(v) for _,v in sorted(clusters.items())]
        interactions[family]={'F_version_delta_minus_C_version_delta_pt':100*mean(values),'seed_95pct_pt':interval(values),
                              'matched_conditions':len(f),'seed_blocks':len(values),
                              'interpretation':'AI-dependent change sensitivity within frozen recipes/opponents; not a causal effect of one card or automatic recipe decision'}
    ledger=read(LOCAL/'operations.json');assert ledger['active'] is False
    seconds=sum(s['seconds'] for s in ledger['sessions'] if s['stage']=='compare')
    telemetry=[json.loads(line) for line in (LOCAL/'telemetry.jsonl').read_text(encoding='utf-8').splitlines()]
    complete=[r for r in physical.values() if r['completed']]
    resource={'inherited_seconds':INHERITED,'functional_reserved_seconds':FUNCTIONAL,'new_session_seconds':ledger['seconds'],
              'cumulative_seconds':INHERITED+FUNCTIONAL+ledger['seconds'],'budget_seconds':7200,'compare_session_seconds':seconds,
              'pilot_session_seconds':sum(s['seconds'] for s in ledger['sessions'] if s['stage']=='pilot'),
              'workers_max':4,'memory_limit_mib':4096,'priority':'Below Normal','temperature_c':None,
              'sampled_job_peak_commit_mib':max(r['job_peak_commit_mib'] or 0 for r in telemetry),
              'worker_peak_rss_mib':max(r['peak_rss_bytes'] for r in physical.values())/1024**2,
              'system_CPU_percent':quantiles([r['cpu_total_percent'] for r in telemetry]),'operations_active':False}
    assert resource['cumulative_seconds']<=7200
    result={'schema':'s12-version-results-1','status':'all_frozen_conditions_recorded','plan_hash':content_hash(plan),'scope':scope,
            'rule_revision':plan['rule_revision'],'card_effect_revision':plan['card_effect_revision'],
            'physical_games':len(physical),'physical_completed':len(complete),'physical_draws':sum(r['winner'] is None for r in complete),
            'physical_incomplete':len(physical)-len(complete),'physical_errors':sum(r['error'] is not None for r in physical.values()),
            'logical_focal_candidate_views':sum(map(len,views.values())),'groups':groups,'version_comparisons':comparisons,
            'AI_change_sensitivity_interactions':interactions,'resource':resource,'verification':verification,'pilot_verification':pilot_checks,
            'execution_sessions':ledger['sessions'],
            'throughput':{'physical_games_per_minute':len(complete)*60/seconds,'estimated_seconds_same_4worker_mix':{str(n):n*seconds/len(complete) for n in (100,1000,10000)},'scope':'this version-comparison mix/hardware/load; no guarantee for arbitrary recipes'},
            'sanitized_result_layout':{'index':'pair=(index//2)%36, first=index%2, seed=start+index//72; 24 blocks',
                                       'codes':{'0':'player0 win','1':'player1 win','d':'completed draw','u':'unscored incomplete'}},
            'sanitized_result_batches':{name:{'AI_versions':cell['versions'],'pairs':cell['pairs'],
                    'outcomes':''.join('u' if not physical[name,i]['completed'] else 'd' if physical[name,i]['winner'] is None else str(physical[name,i]['winner']) for i in range(1728)),
                    'state_hashes':[physical[name,i]['state_hash'] for i in range(1728)]} for name,cell in plan['aliases'].items()},
            'limitations':['Paired seed analysis retains shared/self-play dependencies; virtual views are not physical games.',
                           'Four family/AI changes plus matchup/tactical analyses are unadjusted exploratory comparisons.',
                           'Gilly uses existing generic evaluation; no new card-specific priorities or belt damage estimate were added to AI.',
                           'Turn metrics use global turns and omit unobserved turns only when explicitly giving conditional means.',
                           'Compound recipe changes cannot isolate Max Belt/Gilly causal effects.',
                           'Official effect examples for new Lucario provisional cards do not identify owned physical printings.',
                           'Do not pool rule-revision4 Champion scores with revision5 construction-change scores.']}
    write_json(BENCH/'S12_VERSION_RESULTS.json',result)
    print('PHYSICAL',len(physical),'completed',len(complete),'incomplete',result['physical_incomplete'])
    for name,item in comparisons.items():print(name,item['score_difference'],item['win_difference'])
    print('INTERACTIONS',json.dumps(interactions));print('RESOURCE',json.dumps(resource))


if __name__=='__main__':
    main()
