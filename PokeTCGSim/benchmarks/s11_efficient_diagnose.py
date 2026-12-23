"""Reuse retained D1 statistics and fixed fixtures; no new strength games."""
from pathlib import Path
from hashlib import sha256
import json,sys
from time import perf_counter
from statistics import mean
from poketcgsim.agents.optimize import write_json
from poketcgsim.agents.selective.adapter import observe_selective
from poketcgsim.agents.selective.config import SelectiveConfig
from poketcgsim.agents.selective.policy import choose as parent
from poketcgsim.agents.efficient.config import EfficientConfig
from poketcgsim.agents.efficient.policy import choose

ROOT=Path(__file__).resolve().parents[1]
def main():
    sys.path.insert(0,str(ROOT/'tests'));from s11_deck_cases import fixtures
    from test_efficient import winning
    source=ROOT/'benchmarks/S11_SELECTIVE_TACTICAL_RESULTS.json';data=json.loads(source.read_text(encoding='utf-8'))
    old=data['phases']['comparison']['roles']['X']['selective'];rows=[]
    for label,deck,state in [*fixtures(),('baseline-certified-win','lucario',winning())]:
        root=observe_selective(state,state.current,());times={'P':[],'F':[]};decisions={}
        for repeat in range(3):
            for role in (('P','F') if repeat%2==0 else ('F','P')):
                start=perf_counter();decisions[role]=parent(root,deck,101,SelectiveConfig(milliseconds=0)) if role=='P' else choose(root,deck,101,EfficientConfig(milliseconds=0))
                times[role].append(1000*(perf_counter()-start))
        assert decisions['P'].selected.action==decisions['F'].selected.action
        rows.append({'case':label,'deck':deck,'same_action':True,'P_nodes':decisions['P'].selective['nodes'],'F_nodes':decisions['F'].selective['nodes'],
            'mean_ms':{k:mean(v) for k,v in times.items()},'efficiency':{k:v for k,v in decisions['F'].efficiency.items() if k!='baseline_seconds'}})
    result={'schema':'s11-j3c-diagnosis-1','source_sha256':sha256(source.read_bytes()).hexdigest(),
        'retained_D1':{k:old[k] for k in ('counts','reasons','triggers','timing_ms')},'fixed_cases':rows,
        'extra_strength_games':0,'timing_scope':'small reused fixtures, deterministic node mode; not population performance or strength'}
    write_json(ROOT/'benchmarks/S11_EFFICIENT_DIAGNOSIS.json',result);print(json.dumps({'retained_decisions':old['counts']['decisions'],'fixed_cases':len(rows),'same_actions':all(r['same_action'] for r in rows)}))
if __name__=='__main__':main()
