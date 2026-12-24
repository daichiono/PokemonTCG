"""Derived, synthetic legal-trace evidence, never private replay/state export."""
from pathlib import Path
import sys
from types import SimpleNamespace
from dataclasses import replace
from poketcgsim.agents.multiturn.adapter import observe_multiturn
from poketcgsim.agents.multiturn.config import MultiConfig
from poketcgsim.agents.multiturn.search import rollout,RESPONSES
from poketcgsim.agents.search.core import Budget
from poketcgsim.agents.optimize import write_json
from poketcgsim.domain.game import Action
from poketcgsim.rules.engine import apply_action,legal_actions
from poketcgsim.replay.snapshot import state_hash

def main():
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tests'))
    from test_multiturn import fixture
    from test_s5 import scenario
    states=[('two_own_turns',fixture(),'attack')]
    loss=scenario(('lucario','rayquaza'),({'active':['43761','50912'],'energy':['50752','50752'],'damage':320},
        {'active':['50396'],'energy':['50609','50609','50610'],'top':['50609']}))._state
    other=loss.players[1];loss=loss.board(1,replace(other,prizes=other.prizes[:3],deck=other.deck+other.prizes[3:]))
    states.append(('opponent_reply_causes_loss',loss,'end_turn'));rows=[]
    for label,state,kind in states:
        root=observe_multiturn(state,0,());first=next(a for a in root['actions'] if a.kind==kind)
        for response in RESPONSES:
            line=rollout(root,state,first,'lucario',1944200,response,MultiConfig(milliseconds=0),Budget(SimpleNamespace(steps=1024,milliseconds=0)))
            replay=state
            for step in line['path']:
                raw=step['action'];action=Action(raw['actor'],raw['kind'],raw['target'],raw['card'],tuple(raw['payment']))
                assert action in legal_actions(replay) and state_hash(replay)==step['before'];replay,_=apply_action(replay,action);assert state_hash(replay)==step['after']
            rows.append({'fixture':label,'response':response,'all_actions_legal':True,'own_second_turn_reached':5 in line['own_turns'],
                'opponent_actions':line['opponent_actions'],'stop':line['stop'],'result':line['result'],
                'derived_trace':[{'actor':s['perspective'],'turn':s['turn'],'kind':s['action']['kind']} for s in line['path']]})
    write_json(Path(__file__).with_name('s11-j3b-derived-cases.json'),{'synthetic_not_strength_evaluation':True,'extra_strength_games':0,'cases':rows})
    print('Verified four synthetic legal lines; no new strength games.')
if __name__=='__main__':main()
