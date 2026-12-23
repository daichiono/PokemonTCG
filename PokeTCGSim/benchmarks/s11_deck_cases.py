"""Fixed real-recipe fixtures for J2; no deck or rule changes."""
from dataclasses import replace,asdict
import sys
from pathlib import Path
from poketcgsim.rules.engine import legal_actions,apply_action
from poketcgsim.agents.deck_planner.adapter import observe_deck_planner
from poketcgsim.agents.deck_planner.policy import choose
from poketcgsim.agents.deck_planner.config import DeckConfig
from poketcgsim.agents.optimize import write_json

ROOT=Path(__file__).resolve().parents[1];BENCH=ROOT/'benchmarks'

def step(state,kind,predicate=lambda a:True):
    return apply_action(state,next(a for a in legal_actions(state) if a.kind==kind and predicate(a)))[0]

def prizes(state,count):
    b=state.players[0];return state.board(0,replace(b,prizes=b.prizes[:count],deck=b.deck+b.prizes[count:]))

def fixtures():
    sys.path.insert(0,str(ROOT/'tests'))
    from test_s5 import scenario
    water=scenario(('water','rayquaza'),({'active':['46705','46706'],'energy':['47905'],'bench':[['49653']],
        'hand':['47858','50847']},{'active':['50396'],'damage':40}))._state
    water=step(step(step(water,'stadium_play'),'surfing_beach'),'mighty_accept')
    copy=scenario(('slowking','rayquaza'),({'active':['45977','45978'],'energy':['48307','48307'],
        'hand':['46402','45939']},{'active':['50396'],'damage':200}))._state
    copy=step(copy,'stadium_play')
    bomb=scenario(('lucario','rayquaza'),({'active':['43761','50912'],'energy':['50752','50752'],
        'bench':[['45893','46726','48596']]},{'active':['50396'],'damage':80,'bench':[['48543']]}))._state
    other=bomb.players[1];bomb=bomb.board(1,replace(other,bench=(replace(other.bench[0],damage=130),)))
    bomb=prizes(bomb,5)
    ray=scenario(('rayquaza','lucario'),({'active':['50396'],'energy':['50609','50610'],'bench':[['48543']],
        'hand':['50609','50609','50609']},{'active':['43761','50912'],'damage':80}))._state
    dragon=scenario(('dragapult','lucario'),({'active':['46779','46780','48656'],'energy':['50609','48307']},
        {'active':['43263'],'bench':[['43761'],['43761']]}))._state
    b=dragon.players[1];dragon=dragon.board(1,replace(b,bench=tuple(replace(p,damage=50) for p in b.bench)))
    dragon=prizes(dragon,3);dragon=step(dragon,'attack',lambda a:a.target=='1');dragon=step(dragon,'phantom_counters')
    return [('water-known-transform','water',water),('slowking-known-academy','slowking',copy),
        ('lucario-bomb-before-attack','lucario',bomb),('rayquaza-known-acceleration','rayquaza',ray),
        ('dragapult-counter-distribution','dragapult',dragon)]

def main():
    rows=[]
    for label,deck,state in fixtures():
        obs=observe_deck_planner(state,state.current,())
        d=choose(obs,deck,101,DeckConfig(milliseconds=0))
        rows.append({'label':label,'deck':deck,'phase':state.phase,'selective':d.selective,'deckplan':d.deckplan})
        print(label,d.selected.action.kind,d.selective['reason'],d.selective['nodes'])
    write_json(BENCH/'s11-j2-cases.json',{'schema':'s11-j2-cases-1','cases':rows,'new_strength_games':0})

if __name__=='__main__':main()
