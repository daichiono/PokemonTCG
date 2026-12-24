from importlib import import_module
from dataclasses import dataclass,asdict
from poketcgsim.agents.policy import Heuristic

DECKS=('water','slowking','lucario','rayquaza','dragapult')

@dataclass(frozen=True)
class Plan:
    kind:str
    name:str
    targets:tuple
    prerequisites:dict
    conditional:bool=False
    def document(self):return asdict(self)

def module(deck):
    if deck not in DECKS:raise ValueError('Unsupported J2 deck')
    return import_module(__name__+'.'+deck)

def generate(obs,deck):return module(deck).generate(Heuristic(obs,deck,'deck'))

def candidates(obs,deck,decision,width):
    e=Heuristic(obs,deck,'deck');plugin=module(deck)
    safe=[c for c in decision.candidates if not any(f.code=='risk' and f.value<=-500 for f in c.factors)] or list(decision.candidates)
    ranked=sorted(safe,key=lambda c:-c.score)
    # Keep B's best action and generic diversity. Deck guidance only orders
    # *legal* alternatives; it cannot invent or bypass a rule transition.
    chosen=ranked[:1]
    guided=sorted(safe,key=lambda c:(plugin.relevance(e,c.action),c.score),reverse=True)
    for c in guided:
        if plugin.relevance(e,c.action)<=0:break
        if c not in chosen:chosen.append(c)
        if len(chosen)>=max(2,width-1):break
    for c in ranked:
        if len(chosen)>=width:break
        if c not in chosen and c.action.kind not in {x.action.kind for x in chosen}:chosen.append(c)
    for c in ranked:
        if len(chosen)>=width:break
        if c not in chosen:chosen.append(c)
    return chosen[:width]

def progress(obs,deck):return module(deck).progress(Heuristic(obs,deck,'deck'))

def finish_possible(e):return e.own['prize_count']<=3 or len(e.opposing)==1

def current_cards(e):return tuple(e.definition(p.stack[-1]).id for p in e.field)
