"""Summarize frozen pilot/independent results; never launch matches."""
from contextlib import closing
from collections import Counter
from pathlib import Path
import json,sqlite3
from statistics import mean,median
from hashlib import sha256
from dataclasses import asdict
from poketcgsim.agents.optimize import write_json
from poketcgsim.agents.multiturn.config import load
from poketcgsim.storage.snapshot import content_hash
from s11_multiturn_study import ROOT,PLAN,LOCAL,BENCH,read,INHERITED,VALIDATION

def verified_plan():
    plan=read(PLAN);transition=read(BENCH/'s11-j3b-infrastructure-transition.json')
    for name,digest in plan['sources'].items():
        current=sha256((ROOT/name).read_bytes()).hexdigest()
        if current==digest:continue
        if (name!=transition['path'] or digest!=transition['old_sha256'] or current!=transition['new_sha256']
            or sha256((ROOT/transition['frozen_source']).read_bytes()).hexdigest()!=digest):raise ValueError('Unrecognized frozen source change: '+name)
    for role in ('R','S'):
        if asdict(load(plan['versions'][role]))!=plan['configs'][role]:raise ValueError('Frozen profile differs')
    return plan

def percentile(values,q):
    values=sorted(values);return values[int(q*(len(values)-1))] if values else None
def summary(rows,version):
    wins=losses=draws=0;times=[];counts=Counter();reasons=Counter();decks={};byseed={}
    for report in rows:
        side=report['versions'].index(version);winner=report['winner'];deck=report['decks'][side]
        wins+=winner==side;losses+=winner is not None and winner!=side;draws+=winner is None
        entry=decks.setdefault(deck,{'wins':0,'losses':0,'draws':0});entry['wins']+=winner==side;entry['losses']+=winner is not None and winner!=side;entry['draws']+=winner is None
        byseed.setdefault(report['seed'],[]).append(1 if winner==side else .5 if winner is None else 0)
        times.extend(report['decision_ms'][side]);counts.update(report['multiturn_counts']);reasons.update(report['multiturn_reasons'])
    return {'games':len(rows),'wins':wins,'losses':losses,'draws':draws,'win_rate':wins/len(rows) if rows else None,
        'score_rate':(wins+.5*draws)/len(rows) if rows else None,'by_deck':decks,'seed_score_rates':{k:mean(v) for k,v in byseed.items()},
        'decision_ms':{'count':len(times),'mean':mean(times) if times else None,'median':median(times) if times else None,'p95':percentile(times,.95),'max':max(times) if times else None},
        'counts':dict(counts),'reasons':dict(reasons)}

def main():
    plan=verified_plan();scope=read(LOCAL/'independent-scope.json');ledger=read(LOCAL/'operations.json');roles={'P':[],'R':[]};pilot=[];max_nodes=0
    assert scope['plan_hash']==content_hash(plan)
    for stage in ('pilot','comparison'):
        for path in (LOCAL/stage).glob('*.sqlite3'):
            with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
                rows=[json.loads(r[0]) for r in db.execute('select report from results order by id')]
                status=json.loads(db.execute("select value from meta where key='status'").fetchone()[0]);assert status=='finished',str(path)
            assert all(r['completed'] and not r['error'] for r in rows)
            max_nodes=max(max_nodes,max(r['max_combined_nodes'] for r in rows))
            if stage=='pilot':pilot.extend(rows)
            else:roles[path.stem[0]].extend(rows)
    expected=40*scope['seeds'];assert all(len(rows)==expected for rows in roles.values())
    keys=lambda rows:sorted((tuple(r['decks']),r['seed'],r['first'],r['versions'].index(plan['versions']['R']) if plan['versions']['R'] in r['versions'] else r['versions'].index(plan['versions']['P'])) for r in rows)
    assert keys(roles['P'])==keys(roles['R'])
    summaries={role:summary(rows,plan['versions'][role]) for role,rows in roles.items()}
    paired={seed:100*(summaries['R']['seed_score_rates'][seed]-summaries['P']['seed_score_rates'][seed]) for seed in summaries['P']['seed_score_rates']}
    telemetry=[json.loads(line) for line in (LOCAL/'telemetry.jsonl').read_text(encoding='utf-8').splitlines()] if (LOCAL/'telemetry.jsonl').exists() else []
    validation=read(BENCH/'s11-j3b-validation.json') if (BENCH/'s11-j3b-validation.json').exists() else {'accounted_seconds':VALIDATION}
    accounted=max(VALIDATION,validation['accounted_seconds'])
    result={'schema':'s11-j3b-results-1','versions':plan['versions'],'independent_scope':scope,'pilot_games':len(pilot),'independent_games':sum(map(len,roles.values())),
        'independent':summaries,'paired_seed_score_difference_pt':paired,'score_difference_pt':100*(summaries['R']['score_rate']-summaries['P']['score_rate']),
        'max_combined_nodes':max_nodes,'complete':True,'operations_active':ledger['active'],
        'resources':{'new_match_seconds':ledger['seconds'],'inherited_seconds':INHERITED,'functional_reserved_seconds':VALIDATION,'functional_accounted_seconds':accounted,
            'conservative_total_seconds':INHERITED+accounted+ledger['seconds'],'limit_seconds':3600,
            'cpu_mean_percent':mean(t['cpu_total_percent'] for t in telemetry) if telemetry else None,
            'cpu_max_percent':max((t['cpu_total_percent'] for t in telemetry),default=None),
            'job_peak_mib':max((t['job_peak_commit_mib'] for t in telemetry if t['job_peak_commit_mib'] is not None),default=None),'temperature_c':None},
        'counter_semantics':{'two_own_turn_lines':'actor actions across multiple turn numbers; includes promotion/prize control during opponent turn, not a count of two actual attacking turns'},
        'limitations':['two independent seeds; no statistical improvement claim','two fixed response policies, not exhaustive minimax',
            'belief-conditional executable paths, never a guaranteed live win','D1 retained on incomplete horizon or time stop','formal AI, weights, rules and recipes unchanged']}
    write_json(BENCH/'S11_MULTITURN_RESULTS.json',result);write_json(BENCH/'s11-j3b-independent-scope.json',scope)
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
