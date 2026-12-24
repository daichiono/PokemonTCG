from copy import deepcopy
from dataclasses import dataclass,field,asdict
from time import perf_counter
from types import SimpleNamespace
import json
from poketcgsim.agents.policy import Decision
from poketcgsim.agents.search.core import Budget,Exhausted
from poketcgsim.agents.selective.policy import choose as choose_parent
from poketcgsim.agents.selective.config import SelectiveConfig
from .search import compare,gate,RESPONSES

@dataclass(frozen=True)
class MultiDecision(Decision):
    selective:dict=field(default_factory=dict,compare=False)
    multiturn:dict=field(default_factory=dict,compare=False)
    def __post_init__(self):
        for name in ('selective','multiturn'):object.__setattr__(self,name,json.loads(json.dumps(getattr(self,name),ensure_ascii=False)))
    def document(self):return {**super().document(),'selective':deepcopy(self.selective),'multiturn':deepcopy(self.multiturn)}

def from_document(doc):
    from poketcgsim.agents.tactical.policy import from_document as parse
    decision=parse(doc)
    if not isinstance(doc.get('selective'),dict) or not isinstance(doc.get('multiturn'),dict):raise ValueError('Missing multi-turn diagnostics')
    return MultiDecision(decision.selected_index,decision.candidates,doc['selective'],doc['multiturn'])

def choose(root,deck,seed,config):
    config.validate();started=perf_counter()
    # Freeze D1 exactly, including its original strict safety gate and weights.
    parent=choose_parent(root,deck,seed,SelectiveConfig(evaluator=config.evaluator))
    parent_nodes=parent.selective['nodes'];previous=root.get('_multiturn_previous') or {}
    replay=root.get('_multiturn_replay');forced_replay_stop=None
    steps=max(0,config.steps-parent_nodes)
    if replay is not None:
        count=replay.get('new_nodes')
        if type(count) is not int or not 0<=count<=steps:raise ValueError('Invalid multi-turn replay node count')
        steps=count;forced_replay_stop=replay.get('reason') if replay.get('reason') in ('time_safety','node_budget_incomplete') else None
    budget=Budget(SimpleNamespace(steps=steps,milliseconds=0 if replay else config.milliseconds));budget.started=started
    report={'mode':config.mode,'baseline_action':asdict(parent.selected.action),'final_action':asdict(parent.selected.action),
        'triggered':False,'approved':False,'overridden':False,'new_nodes':0,'parent_nodes':parent_nodes,
        'paired_conditions':0,'required_conditions':config.samples*len(RESPONSES),'comparisons':[],
        'selected_branch':0,'actor':root['player'],'root_turn':root['turn'],'root_step':root['step'],
        'replan':'new' if not previous else 'replanned_after_response' if previous.get('root_turn')!=root['turn'] else 'replanned_after_observation',
        'guaranteed_win':False,'uncertainty':'finite S7 beliefs and two response policies; no all-response guarantee',
        'execution':'first action only; regenerate beliefs and replan at each real observation'}
    def finish(index,reason):
        report.update(reason=reason,new_nodes=budget.transitions,seconds=perf_counter()-started)
        return MultiDecision(index,parent.candidates,parent.selective,report)
    if config.mode=='disabled':return finish(parent.selected_index,'disabled')
    if root['phase']!='main' or len(root['actions'])<=1 or root['turn']==1:return finish(parent.selected_index,'forced_or_first_turn')
    certified=(parent.selective.get('baseline_route') or {}).get('results') or []
    if (certified and all(r['win'] for r in certified)) or parent.selective['reason'] in ('WIN_NOW','baseline_certified_win','baseline_immediate_win','AVOID_CRITICAL_LOSS') or parent.selective['overridden']:
        return finish(parent.selected_index,'D1_certified_or_critical_action_protected')
    own,other=root['players'][root['player']],root['players'][1-root['player']]
    if min(own['prize_count'],other['prize_count'])>3:return finish(parent.selected_index,'outside_prize_race_trigger')
    alternatives=sorted((c for c in parent.candidates if c.action!=parent.selected.action),key=lambda c:-c.score)
    if not alternatives:return finish(parent.selected_index,'no_root_alternative')
    if '_search_sample' not in root:return finish(parent.selected_index,'sampler_unavailable')
    report['triggered']=True
    actions=[parent.selected.action,alternatives[0].action]
    report['candidate_actions']=[asdict(a) for a in actions]
    try:results=compare(root,deck,seed,config,budget,actions,report)
    except Exhausted:
        return finish(parent.selected_index,'time_safety' if budget.stop=='time' or forced_replay_stop=='time_safety' else 'node_budget_incomplete')
    except ValueError:return finish(parent.selected_index,'reconstruction_or_legality_failed')
    if forced_replay_stop:return finish(parent.selected_index,forced_replay_stop)
    approved,reason=gate(results[0],results[1],report['required_conditions']);report['approved']=approved
    if not approved:return finish(parent.selected_index,reason)
    report['proposed_branch']=1
    if config.mode=='shadow':return finish(parent.selected_index,'shadow_'+reason)
    action=actions[1]
    if action not in root['actions']:return finish(parent.selected_index,'first_action_invalidated')
    report.update(overridden=True,selected_branch=1,final_action=asdict(action))
    return finish(next(i for i,c in enumerate(parent.candidates) if c.action==action),reason)
