from dataclasses import dataclass,field,asdict,replace
from copy import deepcopy
from time import perf_counter
from types import SimpleNamespace
import json
from poketcgsim.agents.policy import Decision
from poketcgsim.agents.efficient.policy import choose as parent_choose
from poketcgsim.agents.efficient.config import load as load_parent
from poketcgsim.agents.search.core import Exhausted
from poketcgsim.agents.multiturn.search import compare,gate
from .core import SharedBudget,propose

@dataclass(frozen=True)
class IntegratedDecision(Decision):
    selective:dict=field(default_factory=dict,compare=False)
    efficiency:dict=field(default_factory=dict,compare=False)
    integration:dict=field(default_factory=dict,compare=False)
    def __post_init__(self):
        for key in ('selective','efficiency','integration'):object.__setattr__(self,key,json.loads(json.dumps(getattr(self,key),ensure_ascii=False)))
    def document(self):return {**super().document(),**{k:deepcopy(getattr(self,k)) for k in ('selective','efficiency','integration')}}
def from_document(raw):
    from poketcgsim.agents.tactical.policy import from_document as parse
    base=parse(raw)
    if any(not isinstance(raw.get(k),dict) for k in ('selective','efficiency','integration')):raise ValueError('Missing integration diagnostics')
    return IntegratedDecision(base.selected_index,base.candidates,raw['selective'],raw['efficiency'],raw['integration'])

def choose(root,deck,seed,config):
    config.validate();started=perf_counter();parent_config=load_parent(config.parent)
    if not config.milliseconds:parent_config=replace(parent_config,milliseconds=0)
    parent=parent_choose(root,deck,seed,parent_config);saved=root.get('_integration_replay');previous=root.get('_integration_previous') or {}
    cap=config.extra_steps
    if saved is not None:
        n=saved.get('new_nodes');p=saved.get('proposal_nodes')
        if type(n) is not int or not 0<=n<=cap or type(p) is not int or not 0<=p<=min(n,config.proposal_steps):raise ValueError('Invalid integration replay counts')
        cap=n
    shared=SharedBudget(config,started,cap,node_mode=bool(saved is not None or not config.milliseconds))
    action=asdict(parent.selected.action)
    report={'mode':config.mode,'shadow':config.shadow,'parent_action':action,'final_action':action,'parent_nodes':parent.selective['nodes'],
        'triggered':False,'proposal':None,'proposal_nodes':0,'comparisons':[],'paired_conditions':0,'required_conditions':4,
        'approved':False,'overridden':False,'selected_branch':0,'guaranteed_win':False,'root_turn':root['turn'],
        'replan':'new' if not previous else 'replanned_after_response' if previous.get('root_turn')!=root['turn'] else 'replanned_after_observation',
        'execution':'first action only; F and belief reconstruction restarted after each actual observation'}
    def finish(index,reason):
        report.update(reason=reason,new_nodes=shared.transitions,seconds=perf_counter()-started)
        return IntegratedDecision(index,parent.candidates,parent.selective,parent.efficiency,report)
    if config.mode=='disabled':return finish(parent.selected_index,'disabled')
    certified=(parent.selective.get('baseline_route') or {}).get('results') or []
    if parent.selective['overridden'] or (certified and all(r['win'] for r in certified)) or parent.selective['reason'] in ('baseline_immediate_win','AVOID_CRITICAL_LOSS'):
        return finish(parent.selected_index,'F_certified_or_critical_action_protected')
    if root['phase']!='main' or len(root['actions'])<=1 or parent.selective['reason']!='baseline_incomparable':return finish(parent.selected_index,'F_retained_outside_integration_trigger')
    if '_search_sample' not in root:return finish(parent.selected_index,'sampler_unavailable')
    report['triggered']=True
    stopped=('stage_time_safety','stage_node_incomplete')
    if saved is not None and saved.get('reason') in stopped:
        # As in F's clock-stop replay: verify F and strict bounds, discard partial
        # proposal/validation diagnostics, and never promote an unfinished plan.
        if (saved.get('approved') or saved.get('overridden') or saved.get('proposal') is not None or saved.get('comparisons')!=[]
            or saved.get('final_action')!=json.loads(json.dumps(action))):raise ValueError('Interrupted integration cannot override F')
        shared.budget.transitions=saved['new_nodes'];report['proposal_nodes']=saved['proposal_nodes'];report['partial_diagnostics_discarded']=True
        return finish(parent.selected_index,saved['reason'])
    try:
        candidate=propose(root,deck,seed,config,shared,report,proposal_cap=saved['proposal_nodes'] if saved is not None else None)
        if candidate is None:return finish(parent.selected_index,'no_completed_search_proposal')
        if candidate==parent.selected.action:return finish(parent.selected_index,'search_agrees_with_F')
        matching=next((c for c in parent.candidates if c.action==candidate),None)
        if matching is None:return finish(parent.selected_index,'proposal_not_root_legal')
        if any(f.code=='risk' and f.value<=-500 for f in matching.factors):return finish(parent.selected_index,'F_safety_rejects_proposal')
        comparison=SimpleNamespace(evaluator=parent_config.evaluator,samples=2,rollout=config.validation_rollout)
        rows=compare(root,deck,seed,comparison,shared,[parent.selected.action,candidate],report)
    except Exhausted:
        report.update(proposal=None,comparisons=[],paired_conditions=0,approved=False,overridden=False,partial_diagnostics_discarded=True)
        return finish(parent.selected_index,'stage_time_safety' if shared.stop=='time' else 'stage_node_incomplete')
    except ValueError:return finish(parent.selected_index,'reconstruction_or_legality_failed')
    approved,reason=gate(rows[0],rows[1],4);report['approved']=approved
    if not approved:return finish(parent.selected_index,reason)
    if config.shadow:return finish(parent.selected_index,'shadow_paired_model_improvement')
    report.update(overridden=True,selected_branch=1,final_action=asdict(candidate))
    return finish(next(i for i,c in enumerate(parent.candidates) if c.action==candidate),'paired_model_improvement_not_certificate')
