from random import Random
from types import SimpleNamespace
from time import perf_counter
from dataclasses import asdict
from poketcgsim.agents.search.core import Budget,Exhausted
from poketcgsim.agents.search.config import SearchConfig
from poketcgsim.agents.search import beam,ismcts

class SharedBudget:
    def __init__(self,config,started,steps,node_mode=False):
        self.budget=Budget(SimpleNamespace(steps=steps,milliseconds=0 if node_mode else config.stage_milliseconds))
        self.started=started;self.milliseconds=0 if node_mode else config.milliseconds;self.stop=None
    @property
    def transitions(self):return self.budget.transitions
    def check_time(self):
        if self.milliseconds and 1000*(perf_counter()-self.started)>=self.milliseconds:
            self.stop='time';raise Exhausted
        if self.budget.config.milliseconds and 1000*(perf_counter()-self.budget.started)>=self.budget.config.milliseconds:
            self.stop='time';raise Exhausted
    def check(self):
        self.check_time()
        try:self.budget.check()
        except Exhausted:self.stop=self.budget.stop;raise
    def apply(self,state,action):
        self.check()
        try:return self.budget.apply(state,action)
        except Exhausted:self.stop=self.budget.stop;raise

class ProposalBudget:
    def __init__(self,shared,steps):self.shared=shared;self.steps=steps;self.origin=shared.transitions;self.stop=None
    @property
    def transitions(self):return self.shared.transitions-self.origin
    def check(self):
        if self.transitions>=self.steps:self.stop='steps';raise Exhausted
        self.shared.check()
    def apply(self,state,action):self.check();return self.shared.apply(state,action)

def propose(root,deck,seed,config,shared,report,proposal_cap=None):
    mode=config.mode
    if mode=='hybrid':mode='ismcts' if any(a.kind in ('attack','copy_attack','bomb','boss','prime') for a in root['actions']) else 'beam'
    settings=SearchConfig(mode=mode,width=2,depth=2,samples=2,iterations=2,steps=config.proposal_steps,rollout=8,milliseconds=0)
    budget=ProposalBudget(shared,min(config.proposal_steps,config.extra_steps) if proposal_cap is None else proposal_cap)
    info={};rng=Random(f'j4:{seed}:{root["player"]}:{root["step"]}')
    try:results=(beam if mode=='beam' else ismcts).search(root,deck,settings,seed,budget,rng,info)
    except Exhausted:results={}
    report['proposal_nodes']=budget.transitions
    report['proposal']={'mode':mode,'completed_iterations':info.get('iterations'),
        'candidates':[{'action':asdict(a),**values} for a,values in results.items()],
        'interpretation':'retained S10 estimates propose only; not a win probability or adoption certificate'}
    if shared.stop is not None:raise Exhausted
    shared.check_time()
    if shared.transitions>=config.extra_steps:
        shared.stop='steps';raise Exhausted
    if not results:return None
    return max(results,key=lambda a:(results[a]['value'],results[a]['visits']))
