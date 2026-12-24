"""Re-use seven fixed functional positions; no new strength games."""
from pathlib import Path
from dataclasses import asdict,replace
import sys,json
from poketcgsim.agents.integrated.config import IntegratedConfig
from poketcgsim.agents.integrated.adapter import observe_integrated
from poketcgsim.agents.integrated.policy import choose
from poketcgsim.agents.efficient.config import load
from poketcgsim.agents.efficient.policy import choose as parent
from poketcgsim.agents.optimize import write_json

ROOT=Path(__file__).resolve().parents[1]

def main():
    sys.path.insert(0,str(ROOT/'tests'))
    from s11_deck_cases import fixtures
    from test_efficient import winning
    from test_integrated import fixture
    rows=[]
    for label,deck,state in [*fixtures(),('F-certified-win','lucario',winning()),('unresolved-boundary','lucario',fixture())]:
        root=observe_integrated(state,state.current,());cfg=IntegratedConfig(milliseconds=0)
        base=parent(root,deck,2544201,replace(load(cfg.parent),milliseconds=0))
        modes={}
        for mode in ('beam','ismcts','hybrid'):
            decision=choose(root,deck,2544201,replace(cfg,mode=mode));report=decision.integration
            assert report['parent_action']==json.loads(json.dumps(asdict(base.selected.action)))
            assert report['parent_nodes']+report['new_nodes']<=384
            modes[mode]={k:report[k] for k in ('reason','triggered','approved','overridden','parent_nodes','new_nodes','proposal_nodes','paired_conditions')}
            modes[mode]['same_action_as_F']=decision.selected.action==base.selected.action
        rows.append({'label':label,'deck':deck,'F_reason':base.selective['reason'],'modes':modes})
    result={'schema':'s11-j4-functional-diagnosis-1','fixed_positions':rows,'new_strength_games':0,
        'limitations':'synthetic existing recipes and deterministic node mode; not strength or runtime evidence'}
    write_json(ROOT/'benchmarks/S11_INTEGRATED_DIAGNOSIS.json',result)
    print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
