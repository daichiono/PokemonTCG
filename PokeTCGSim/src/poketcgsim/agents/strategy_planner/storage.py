"""Separate private analysis documents; existing AI/replay formats stay intact."""
from copy import deepcopy
from poketcgsim.storage.snapshot import content_hash
from .plans import fingerprint,HORIZON,LIMIT

def document(report):
    payload={'schema_version':1,'planner_fingerprint':fingerprint(),'report':deepcopy(report)}
    return {**payload,'content_hash':content_hash(payload)}

def parse(raw):
    if not isinstance(raw,dict) or set(raw)!={'schema_version','planner_fingerprint','report','content_hash'}:raise ValueError('Invalid J3 document')
    payload={k:v for k,v in raw.items() if k!='content_hash'}
    if raw['schema_version']!=1 or raw['planner_fingerprint']!=fingerprint() or raw['content_hash']!=content_hash(payload):raise ValueError('J3 source or document differs')
    report=raw['report']
    if (not isinstance(report,dict) or report.get('horizon')!=HORIZON or report.get('limit')!=LIMIT
        or report.get('action_override') is not False or report.get('unknown_future_used') is not False
        or len(report.get('plans',[]))>LIMIT or report.get('planner_version')!='s11j3-shadow-'+fingerprint().split(':')[1][:16]):raise ValueError('Invalid J3 report')
    for plan in report['plans']:
        if not plan.get('conditional') or plan.get('certified_win') is not False or not 1<=plan.get('attack_opportunities',0)<=HORIZON:raise ValueError('Invalid J3 certificate flag')
    return deepcopy(report)
