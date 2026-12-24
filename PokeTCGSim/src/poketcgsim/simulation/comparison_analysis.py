"""Read-only S13-B paired analysis. Seed blocks, never views, are CI units."""
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
from itertools import combinations
from math import ceil
from pathlib import Path
from random import Random
from statistics import mean, median
import json

from poketcgsim.simulation.version_compare import connect, StatusTracker
from poketcgsim.simulation.comparison_tactics import SCHEMA as TACTICS, DEFINITIONS
from poketcgsim.storage.checkpoint import write_json
from poketcgsim.storage.recipe_catalog import require
from poketcgsim.storage.snapshot import content_hash

SCHEMA='s13-comparison-analysis-1'
METHOD={'confidence':.95,'method':'percentile bootstrap of complete paired seed blocks',
        'resamples':2000,'random_seed':91217,'minimum_seed_blocks':2,
        'multiplicity':'unadjusted; all comparisons exploratory; no automatic adoption',
        'point':'new minus old, percentage points; completed draws score 0.5, win 0',
        'missing':'joint-complete pair point and full-planned worst/best bounds; CI only on fully complete seed blocks',
        'limitations':'Few seeds can produce degenerate intervals. No causal single-card or human-skill inference.'}


def interval(values):
    if len(values)<2:return None
    rng=Random(METHOD['random_seed']);n=len(values)
    boot=sorted(mean(rng.choices(values,k=n)) for _ in range(METHOD['resamples']))
    return [100*boot[49],100*boot[1949]]


def score(row,win=False):
    r=row['report']
    if r is None or not r['completed']:return None
    return float(r['winner']==row['side']) if r['winner'] is not None else 0. if win else .5


def quantiles(values):
    return {'observed':len(values),'mean_when_observed':mean(values) if values else None,
            'median_when_observed':median(values) if values else None,
            'p95_when_observed':sorted(values)[ceil(.95*len(values))-1] if values else None}


def tactical_value(row,field):
    r=row['report']
    if r is None:return False,None
    # Legacy A has only first_attack. Never infer missing telemetry from a seed.
    data=r.get('tactical')
    if data is not None:
        require(isinstance(data,dict) and data.get('schema')==TACTICS,'戦術指標の保存版が不正です')
        values=data.get(field)
    elif field=='first_attack':values=r.get('first_attack')
    else:return False,None
    if values is None:return False,None
    require(isinstance(values,list) and len(values)==2,'戦術指標の配列が不正です')
    value=values[row['side']]
    require(value is None or type(value) is int and value>=(0 if field=='mulligans' else 1),'戦術指標の値が不正です')
    return True,value


def tactical_summary(rows):
    result={}
    for field in ('mulligans','first_evolution','first_attack','first_direct_damage'):
        values=[];counts=Counter()
        for row in rows:
            r=row['report'];available,value=tactical_value(row,field)
            if r is None:counts['pending']+=1
            elif not available:counts['not_collected']+=1
            elif value is not None:values.append(value)
            elif r['completed']:counts['completed_without_event']+=1
            else:counts['incomplete_without_event']+=1
        item={'planned_views':len(rows),**{k:counts[k] for k in ('pending','not_collected','completed_without_event','incomplete_without_event')},**quantiles(values)}
        if field=='mulligans':
            item.update(mulligan_rate=sum(v>0 for v in values)/len(values) if values else None,unit='setup redraw count')
        else:
            denominator=len(values)+counts['completed_without_event']+counts['incomplete_without_event']
            item.update(not_observed_fraction=(counts['completed_without_event']+counts['incomplete_without_event'])/denominator if denominator else None,
                        unit='global turn',own_turn_when_observed=quantiles([(v+1)//2 for v in values]))
        result[field]=item
    return result


def summary(rows):
    counts=Counter();values=[];physical=set()
    for row in rows:
        physical.add(row['id']);r=row['report'];value=score(row)
        if r is None:counts['pending']+=1
        elif not r['completed']:counts[r['reason']]+=1
        else:
            values.append(value);counts['draws' if r['winner'] is None else 'wins' if value==1 else 'losses']+=1
    missing=len(rows)-len(values);n=len(rows)
    return {'planned_views':n,'unique_physical_conditions':len(physical),'completed_views':len(values),
            **{k:counts[k] for k in ('wins','losses','draws','pending','error','timeout','step_limit')},
            'completion_rate':len(values)/n if n else None,'win_rate':counts['wins']/len(values) if values else None,
            'score_rate':mean(values) if values else None,
            'planned_win_rate_bounds':[counts['wins']/n,(counts['wins']+missing)/n] if n else None,
            'planned_score_rate_bounds':[sum(values)/n,(sum(values)+missing)/n] if n else None,
            'tactical':tactical_summary(rows)}


def context(row):return (row['opponent_recipe'],row['opponent_ai'],row['side'],row['first'],row['seed'])


def difference_values(new,old,win=False):
    a={context(r):r for r in new};b={context(r):r for r in old}
    require(len(a)==len(new) and len(b)==len(old) and a.keys()==b.keys(),'対応する比較条件が重複または不足しています')
    rows={}
    for key in sorted(a):
        x,y=score(a[key],win),score(b[key],win)
        rows[key]=(None if x is None or y is None else x-y,
                   (0 if x is None else x)-(1 if y is None else y),
                   (1 if x is None else x)-(0 if y is None else y))
    return rows


def delta_summary(rows):
    clusters=defaultdict(list)
    for key,value in rows.items():clusters[key[-1]].append(value)
    full={seed:mean(v[0] for v in vals) for seed,vals in clusters.items() if all(v[0] is not None for v in vals)}
    joint=[v[0] for v in rows.values() if v[0] is not None]
    return {'planned_pairs':len(rows),'jointly_completed_pairs':len(joint),'unscored_pairs':len(rows)-len(joint),
            'joint_complete_delta_pt':100*mean(joint) if joint else None,
            'planned_delta_bounds_pt':[100*mean(v[i] for v in rows.values()) for i in (1,2)] if rows else None,
            'planned_seed_blocks':len(clusters),'complete_seed_blocks':len(full),
            'complete_block_delta_pt':100*mean(full.values()) if full else None,
            'complete_block_95pct_pt':interval(list(full.values())),
            'CI_unavailable_reason':'2つ以上の完全な対応seedが必要です' if len(full)<2 else None,
            'complete_seed_deltas_pt':[{'seed':s,'delta_pt':100*v} for s,v in sorted(full.items())]}


def paired(new,old):
    return {name:delta_summary(difference_values(new,old,win)) for name,win in (('score',False),('win',True))}


DIMENSIONS={'opponent_recipe':lambda r:r['opponent_recipe'],'opponent_AI':lambda r:r['opponent_ai'],
            'opponent_condition':lambda r:r['opponent_recipe']+' / '+r['opponent_ai'],
            'start_order':lambda r:'first' if r['first']==r['side'] else 'second',
            'placement':lambda r:'P'+str(r['side']+1),'seed':lambda r:r['seed']}


def grouped(rows,fn):
    groups=defaultdict(list)
    for row in rows:groups[fn(row)].append(row)
    return groups


def read_comparison(path):
    db,manifest=connect(path)
    with closing(db):
        db.execute('BEGIN');tracker=StatusTracker(manifest);tracker.update(db);status=tracker.summary(db)
        reports={i:json.loads(raw) for i,raw in db.execute('SELECT id,report FROM comparison_results')}
    return manifest,status,reports


def analyze(path):
    return analyze_snapshot(*read_comparison(path))


def analyze_snapshot(manifest,status,reports):
    frozen=manifest['frozen'];cfg=frozen['config'];views=[]
    for job in frozen['jobs']:
        for view in job['views']:
            views.append({**view,'id':job['id'],'first':job['first'],'seed':job['seed'],'report':reports.get(job['id'])})
    groups=grouped(views,lambda r:(r['focal'],r['ai']))
    versions=[]
    for (recipe,ai),rows in sorted(groups.items()):
        versions.append({'recipe':recipe,'ai':ai,'overall':summary(rows),
            'breakdowns':{name:[{'key':key,'summary':summary(part)} for key,part in sorted(grouped(rows,fn).items())] for name,fn in DIMENSIONS.items()}})
    comparisons=[]
    for ai in cfg['ais']:
        new,old=groups[cfg['after'],ai],groups[cfg['before'],ai]
        breakdowns={}
        for name,fn in DIMENSIONS.items():
            a,b=grouped(new,fn),grouped(old,fn)
            breakdowns[name]=[{'key':key,**paired(a[key],b[key])} for key in sorted(a)]
        comparisons.append({'ai':ai,'before':cfg['before'],'after':cfg['after'],**paired(new,old),'breakdowns':breakdowns})
    interactions=[]
    for a,b in combinations(cfg['ais'],2):
        x=difference_values(groups[cfg['after'],a],groups[cfg['before'],a]);y=difference_values(groups[cfg['after'],b],groups[cfg['before'],b])
        require(x.keys()==y.keys(),'AI間で共通比較条件が一致しません')
        rows={k:(None if x[k][0] is None or y[k][0] is None else y[k][0]-x[k][0],y[k][1]-x[k][2],y[k][2]-x[k][1]) for k in x}
        interactions.append({'left_ai':a,'right_ai':b,'direction':'right version delta minus left version delta',**delta_summary(rows)})
    tendencies=[r['score']['joint_complete_delta_pt'] for r in comparisons]
    return {'schema':SCHEMA,'source':'simulation-version-comparison','manifest_hash':manifest['content_hash'],
            'input_results_hash':content_hash([{'id':i,'report':r} for i,r in sorted(reports.items())]),
            'analysis_source_sha256':sha256(Path(__file__).read_bytes()).hexdigest(),'method':dict(METHOD),'metric_definitions':dict(DEFINITIONS),
            'conditions':cfg,'recipe_metadata':frozen['catalog']['payload']['versions'],
            'unscored_conditions':[{'id':j['id'],'recipes':j['recipes'],'ais':j['ais'],'seed':j['seed'],'first':j['first'],
                                    'status':reports[j['id']]['reason'] if j['id'] in reports else 'pending'}
                                   for j in frozen['jobs'] if j['id'] not in reports or not reports[j['id']]['completed']],
            'physical':{k:v for k,v in status.items() if k not in ('manifest','groups','warning')},
            'versions':versions,'comparisons':comparisons,'AI_interactions':interactions,
            'AI_tendency_reversal_requires_review':any(v is not None and v>0 for v in tendencies) and any(v is not None and v<0 for v in tendencies),
            'automatic_adoption':False,'human_records_included':False,
            'notices':['得点率は勝1・分0.5・敗0、勝率は分を含む完走数が分母です。',
                       '実戦数と評価視点は別です。CIは完全な対応seedブロックが単位です。',
                       '対応完走条件の点推定と完全seedのCIは対象が異なる場合があります。欠測幅も確認してください。',
                       '全て探索的・多重比較未調整です。少数seedの区間は不安定で、差ゼロでも同等性を示しません。',
                       '戦術指標の未成立・未収集・未処理・途中停止は区別しています。観測時平均だけで判断しないでください。',
                       '同一seedで同じ隠れ配置や経路は保証されません。構築の自動採否は行いません。']}


def export_analysis(path,output):
    require(not Path(output).exists(),'出力先の既存ファイルは上書きしません')
    document=analyze(path);write_json(output,document);return document
