"""Inspect frozen I2 roles on five existing G trajectories and legal contrasts."""
from collections import Counter
from dataclasses import replace
from hashlib import sha256
import sys

from poketcgsim.agents.observation import agent_observation
from poketcgsim.agents.versions import choose_version
from poketcgsim.agents.optimize import write_json
from poketcgsim.replay.snapshot import validate_state
from poketcgsim.simulation.headless import PreparedDecks, run_headless
from s11_multiplier_ga import ROOT, BENCH, LOCAL, DECKS, snapshot, read


def main():
    state=read(LOCAL/'ga-state.json')
    if 'frozen' not in state: raise ValueError('Freeze all generation decisions first')
    roles={k:state['frozen'][k] for k in ('zero','full','start','trained')}
    snap=snapshot(); prepared=PreparedDecks(snap,DECKS)
    sources=read(BENCH/'s11-g-diagnosis-results.json')['replays']
    result={'schema':'s11-i2-regression-1','roles':roles,'reused_g_games':5,
        'scope':'old trajectories and tactical hypotheses; no new strength seeds or reselection',
        'decisions':0,'by_deck':{},'rayquaza_step10':{},'contrasts':[]}
    for source in sources:
        report=read(ROOT/source['private_trace'])['saved_report']; counts=Counter()
        def inspect(before,decision,obs,after,events):
            if before.current!=source['side']: return
            result['decisions']+=1; counts['decisions']+=1
            decisions={k:choose_version(v,obs,source['deck'],'deck',report['ai_seed']) for k,v in roles.items()}
            for role,d in decisions.items():
                if d.selected.action not in obs['actions']: raise ValueError('Illegal regression action')
                counts[role+'_differs_from_zero']+=d.selected.action!=decisions['zero'].selected.action
            counts['trained_differs_from_start']+=decisions['trained'].selected.action!=decisions['start'].selected.action
            if source['deck']=='rayquaza' and before.step==10:
                for role,d in decisions.items():
                    original=next(c for c in d.candidates if c.action==decision.selected.action)
                    result['rayquaza_step10'][role]={'selected':d.selected.action.kind,
                        'retreat_score':original.score,'retreat_factors':[{'code':f.code,'value':f.value} for f in original.factors],
                        'selected_score':d.selected.score}
        replay=run_headless(prepared,tuple(report['decks']),tuple(report['versions']),report['seed'],report['first'],
                            ai_seed=report['ai_seed'],on_decision=inspect)
        if replay['state_hash']!=source['state_hash']: raise ValueError('Old G trajectory differs')
        result['by_deck'][source['deck']]=dict(counts)
    sys.path.insert(0,str(ROOT/'tests'))
    from test_s5 import scenario
    protect=scenario(('rayquaza','lucario'),({'active':['50396'],'energy':['50609','50609'],
        'damage':270,'bench':[['48543']]},{'active':['43263'],'energy':['50752','50752','50752']}))
    win=scenario(('lucario','rayquaza'),({'active':['43761','50912'],'bench':[['45893','46726']]},
        {'active':['50396'],'damage':250}))
    board=win._state.players[0]
    win._state=win._state.board(0,replace(board,prizes=board.prizes[:1],deck=board.deck+board.prizes[1:]))
    draw=scenario(('dragapult','rayquaza'),({'active':['46779','46780']},{'active':['50396']}))
    reserve=scenario(('dragapult','rayquaza'),({'active':['46779','46780','48656'],
        'energy':['50609','48307'],'bench':[['46779','46780']]},{'active':['50396']}))
    for match in (draw,reserve):
        b=match._state.players[0]
        match._state=match._state.board(0,replace(b,deck=b.deck[:1],discard=b.discard+b.deck[1:]))
    stay=scenario(('dragapult','rayquaza'),({'active':['46662'],'bench':[['46779']]},{'active':['50396']}))
    transition=scenario(('dragapult','rayquaza'),({'active':['46662'],'bench':[['46779','46780','48656']],
        'hand':['50609','48307']},{'active':['50396']}))
    b=transition._state.players[0]
    transition._state=transition._state.board(0,replace(b,hand=(),bench=(replace(b.bench[0],attached=b.hand),)))
    for label,match,deck in [('public-protection-retreat',protect,'rayquaza'),('winning-bomb',win,'lucario'),
            ('draw-needed',draw,'dragapult'),('draw-reserve',reserve,'dragapult'),
            ('disruption-stay',stay,'dragapult'),('disruption-to-main',transition,'dragapult')]:
        validate_state(match._state); obs=agent_observation(match._state,0); rows={}
        for role,version in roles.items():
            d=choose_version(version,obs,deck,'deck',1000045)
            if d.selected.action not in obs['actions']: raise ValueError('Illegal contrast')
            rows[role]={'selected':d.selected.action.kind,'score':d.selected.score}
        if label=='winning-bomb' and any(v['selected']!='bomb' for v in rows.values()):
            raise ValueError('Immediate win guard lost')
        result['contrasts'].append({'label':label,'rows':rows,'meaning':'tactical hypothesis; immediate winning bomb is a fixed safety guard'})
    result['source_sha256']=sha256(__import__('pathlib').Path(__file__).read_bytes()).hexdigest()
    write_json(BENCH/'s11-i2-regression.json',result)
    print('REGRESSION',result['decisions'],'old decision boundaries; frozen roles',roles,flush=True)


if __name__=='__main__': main()
