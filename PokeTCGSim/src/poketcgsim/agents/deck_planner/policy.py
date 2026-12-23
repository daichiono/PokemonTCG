from copy import deepcopy
from dataclasses import dataclass,field,asdict,replace
import json
from time import perf_counter
from poketcgsim.agents.policy import Decision
from poketcgsim.agents.ablation.policy import choose as baseline_choose,load as baseline_load
from poketcgsim.agents.search.core import Budget,Exhausted
from .trigger import triggers
from .search import search
from poketcgsim.agents.selective.comparator import gate,rank

@dataclass(frozen=True)
class DeckDecision(Decision):
    selective:dict=field(default_factory=dict,compare=False)
    deckplan:dict=field(default_factory=dict,compare=False)
    def __post_init__(self):
        object.__setattr__(self,'selective',json.loads(json.dumps(self.selective,ensure_ascii=False)))
        object.__setattr__(self,'deckplan',json.loads(json.dumps(self.deckplan,ensure_ascii=False)))
    def document(self):return {**super().document(),'selective':deepcopy(self.selective),'deckplan':deepcopy(self.deckplan)}

def from_document(doc):
    from poketcgsim.agents.tactical.policy import from_document as parse
    d=parse(doc)
    if not isinstance(doc.get('selective'),dict):raise ValueError('Missing selective diagnostics')
    if not isinstance(doc.get('deckplan'),dict):raise ValueError('Missing deck-plan diagnostics')
    return DeckDecision(d.selected_index,d.candidates,doc['selective'],doc['deckplan'])

def choose(root,deck,seed,config):
    from .plans import generate
    from poketcgsim.agents.selective.policy import choose as parent_choose
    from poketcgsim.agents.selective.config import SelectiveConfig
    config.validate()
    if not config.plugins:
        parent=parent_choose(root,deck,seed,SelectiveConfig(config.evaluator,config.mode,config.width,config.depth,config.steps,config.samples,config.milliseconds))
        return DeckDecision(parent.selected_index,parent.candidates,parent.selective,{'enabled':False,'deck':deck,'plans':[]})
    descriptions=[p.document() for p in generate(root,deck)]
    detail={'enabled':True,'deck':deck,'plans':descriptions,'scope':'known-resource legal single-turn routes; strict D1 gate'}
    started=perf_counter();base=baseline_choose(root,deck,'deck',seed,baseline_load(config.evaluator))
    replay=root.get('_selective_replay')
    if replay:
        nodes=replay.get('nodes')
        if type(nodes) is not int or not 0<=nodes<=config.steps:raise ValueError('Invalid selective replay nodes')
        config=replace(config,milliseconds=0,steps=max(1,nodes))
    reasons,skip=triggers(root,deck,base,config.mode);previous=root.get('_selective_previous',{})
    previous_path=(previous.get('alternative_route') or {}).get('path',[])
    expected_next=previous_path[1] if len(previous_path)>1 else None
    legal_documents=json.loads(json.dumps([asdict(a) for a in root['actions']]))
    previous_invalid=bool(previous.get('overridden') and expected_next is not None and expected_next not in legal_documents)
    report={'baseline_action':asdict(base.selected.action),'final_action':asdict(base.selected.action),
        'triggered':bool(reasons),'triggers':list(reasons),'mode':config.mode,'reason':skip,
        'baseline_route':None,'alternative_route':None,'alternative_found':False,'approved':False,'overridden':False,
        'nodes':0,'seconds':0,'forced':root['phase']!='main' or len(root['actions'])<=1,
        'uncertain_routes':0,'returned_to_B':bool(previous.get('overridden')),
        'previous_plan_invalidated':previous_invalid,'execution':'first action only; recompare to B at each observation'}
    budget=Budget(config);budget.started=started
    def finish(index,reason):
        report.update(reason=reason,nodes=budget.transitions,seconds=perf_counter()-started)
        return DeckDecision(index,base.candidates,report,detail)
    if replay and replay.get('reason')=='time_safety':
        report.update(nodes=replay['nodes'],seconds=perf_counter()-started)
        # A saved clock-stop decision was B-only. Re-run its deterministic
        # baseline/trigger, never turn an unfinished comparison into an override.
        report['nodes']=replay['nodes'];report['reason']='time_safety'
        return DeckDecision(base.selected_index,base.candidates,report,detail)
    if not reasons:return finish(base.selected_index,skip)
    if '_search_sample' not in root:return finish(base.selected_index,'sampler_unavailable')
    completed={}
    try:
        baseline,alternatives,diagnostics=search(root,deck,seed,config,budget,base,completed)
        report.update(diagnostics)
    except Exhausted:
        if budget.stop=='time':return finish(base.selected_index,'time_safety')
        if not completed.get('baseline') or not completed.get('alternatives'):return finish(base.selected_index,'node_budget_incomplete')
        baseline=completed['baseline'];alternatives=completed['alternatives'];report.update(completed.get('diagnostics',{}));report['stop']='node_bound_completed_pairs_only'
    except ValueError:
        return finish(base.selected_index,'reconstruction_failed')
    def serialize(route):
        return None if route is None else {'path':[asdict(a) for a in route['path']], 'results':route['results'],'endpoint':route['endpoint']}
    report['baseline_route']=serialize(baseline);report['alternative_found']=bool(alternatives)
    if baseline is None:
        # A certified terminal win cannot be improved upon by a continuation
        # hidden behind an information boundary. No sampled draw is used.
        wins=[r for r in alternatives if all(x['win'] for x in r['results'])]
        if not wins:return finish(base.selected_index,'baseline_incomparable')
        chosen=wins[0];action=chosen['path'][0]
        if action==base.selected.action:
            report.update(alternative_route=serialize(chosen),certified_continuation=True)
            return finish(base.selected_index,'baseline_first_action_retained')
        report.update(alternative_route=serialize(chosen),approved=True,certainty_exception='known_terminal_win_vs_unresolved_B')
        if config.mode.startswith('shadow_'):return finish(base.selected_index,'shadow_WIN_NOW')
        report.update(overridden=True,returned_to_B=False,previous_plan_invalidated=False,final_action=asdict(action))
        return finish(next(i for i,c in enumerate(base.candidates) if c.action==action),'WIN_NOW')
    if not alternatives:return finish(base.selected_index,'no_comparable_alternative')
    alternatives=sorted(alternatives,key=lambda r:min(rank(x) for x in r['results']),reverse=True)
    chosen=None;reason='no_clear_benefit'
    for route in alternatives:
        gates=[gate(b,a,config.mode) for b,a in zip(baseline['results'],route['results'])]
        if all(yes for yes,_ in gates) and len({r for _,r in gates})==1:
            chosen=route;reason=gates[0][1];break
        reason=gates[0][1] if gates else 'incomparable'
    report['alternative_route']=serialize(chosen or alternatives[0])
    if chosen is None:return finish(base.selected_index,reason)
    action=chosen['path'][0]
    if action==base.selected.action:
        report.update(certified_continuation=True)
        return finish(base.selected_index,'baseline_first_action_retained')
    if action not in root['actions']:return finish(base.selected_index,'first_action_invalidated')
    report.update(approved=True,returned_to_B=False,previous_plan_invalidated=False)
    if config.mode.startswith('shadow_'):return finish(base.selected_index,'shadow_'+reason)
    report.update(overridden=True,final_action=asdict(action))
    return finish(next(i for i,c in enumerate(base.candidates) if c.action==action),reason)
