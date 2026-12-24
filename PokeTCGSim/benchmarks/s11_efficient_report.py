"""Read-only paired speed/cost/quality accounting for frozen J3-C."""
from collections import Counter
from contextlib import closing
from statistics import mean,median
import json,sqlite3
from poketcgsim.agents.optimize import write_json
from poketcgsim.storage.snapshot import content_hash
from s11_efficient_study import LOCAL,BENCH,prepare,read,INHERITED,VALIDATION

def quantiles(values):
    values=sorted(values)
    return {'n':len(values),'mean':mean(values) if values else None,'median':median(values) if values else None,
        'p95':values[int(.95*(len(values)-1))] if values else None,'max':max(values) if values else None}

def summarize(rows,version):
    wins=losses=draws=0;times=[];counts=Counter();reasons=Counter();efficiency=Counter();decks={};seeds={}
    for r in rows:
        side=r['versions'].index(version);winner=r['winner'];wins+=winner==side;losses+=winner is not None and winner!=side;draws+=winner is None
        times.extend(r['decision_ms'][side]);counts.update(r['selective_counts']);reasons.update(r['selective_reasons']);efficiency.update(r['efficiency_counts'])
        deck=decks.setdefault(r['decks'][side],{'wins':0,'losses':0,'draws':0});deck['wins']+=winner==side;deck['losses']+=winner is not None and winner!=side;deck['draws']+=winner is None
        seeds.setdefault(r['seed'],[]).append(1 if winner==side else .5 if winner is None else 0)
    return {'games':len(rows),'wins':wins,'losses':losses,'draws':draws,'win_rate':wins/len(rows),
        'score_rate':(wins+.5*draws)/len(rows),'decision_ms':quantiles(times),'counts':dict(counts),'reasons':dict(reasons),
        'efficiency_counts':dict(efficiency),'trigger_rate':counts['triggered']/counts['decisions'],
        'by_deck':decks,'seed_score_rates':{k:mean(v) for k,v in seeds.items()},
        'transitions_per_override':counts['nodes']/counts['overridden'] if counts['overridden'] else None,
        'total_decision_seconds':sum(times)/1000}

def main():
    plan=prepare();scope=read(LOCAL/'independent-scope.json');assert scope['plan_hash']==content_hash(plan)
    ledger=read(LOCAL/'operations.json');assert not ledger['active'];rows={'P':[],'F':[]};pilot=0;maximum=0
    for stage in ('pilot','comparison'):
        for path in (LOCAL/stage).glob('*.sqlite3'):
            with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
                assert json.loads(db.execute("select value from meta where key='status'").fetchone()[0])=='finished'
                records=[json.loads(r[0]) for r in db.execute('select report from results order by id')]
            assert all(r['completed'] and not r['error'] for r in records)
            maximum=max(maximum,max(r['max_nodes'] for r in records))
            if stage=='pilot':pilot+=len(records)
            else:rows[path.stem[0]].extend(records)
    def key(r,role):return (tuple(r['decks']),r['seed'],r['first'],r['versions'].index(plan['versions'][role]))
    maps={role:{key(r,role):r for r in values} for role,values in rows.items()};assert set(maps['P'])==set(maps['F'])
    assert all(len(v)==40*scope['seeds'] for v in rows.values())
    summary={k:summarize(v,plan['versions'][k]) for k,v in rows.items()}
    paired={seed:100*(summary['F']['seed_score_rates'][seed]-summary['P']['seed_score_rates'][seed]) for seed in summary['P']['seed_score_rates']}
    telemetry=[json.loads(s) for s in (LOCAL/'telemetry.jsonl').read_text(encoding='utf-8').splitlines()] if (LOCAL/'telemetry.jsonl').exists() else []
    result={'schema':'s11-j3c-results-1','versions':plan['versions'],'independent_scope':scope,'pilot_games':pilot,
        'independent_games':sum(map(len,rows.values())),'complete':True,'operations_active':False,'independent':summary,
        'paired_seed_score_difference_pt':paired,'score_difference_pt':100*(summary['F']['score_rate']-summary['P']['score_rate']),
        'mean_ms_reduction_percent':100*(1-summary['F']['decision_ms']['mean']/summary['P']['decision_ms']['mean']),
        'paired_same_final_state_hash':sum(maps['P'][k]['state_hash']==maps['F'][k]['state_hash'] for k in maps['P']),
        'paired_games':len(maps['P']),'max_nodes':maximum,
        'resources':{'new_match_seconds':ledger['seconds'],'inherited_seconds':INHERITED,'functional_reserved_seconds':VALIDATION,
            'conservative_total_seconds':INHERITED+VALIDATION+ledger['seconds'],'limit_seconds':3600,'job_memory_limit_mib':4096,
            'cpu_mean_percent':mean(t['cpu_total_percent'] for t in telemetry) if telemetry else None,
            'cpu_max_percent':max((t['cpu_total_percent'] for t in telemetry),default=None),
            'job_peak_mib':max((t['job_peak_commit_mib'] for t in telemetry if t['job_peak_commit_mib'] is not None),default=None),'temperature_c':None},
        'limits':['two independent seed blocks; no claim of statistical superiority','matched fixed recipes and machine, bounded clock budgets',
            'cache counters exclude partial time-stop work','same final hash is not proof of identical full histories','no official AI/weight/rule/recipe change']}
    write_json(BENCH/'S11_EFFICIENT_RESULTS.json',result);write_json(BENCH/'s11-j3c-independent-scope.json',scope);print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
