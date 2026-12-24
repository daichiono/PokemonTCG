"""Reuse J2 fixtures or a private replay. No new strength games or GA."""
import argparse,json,sys
from pathlib import Path
from statistics import mean,median
from time import perf_counter
from poketcgsim.agents.observation import agent_observation
from poketcgsim.agents.strategy_planner.plans import analyze,fingerprint
from poketcgsim.agents.strategy_planner.storage import document,parse
from poketcgsim.agents.optimize import write_json

ROOT=Path(__file__).resolve().parents[1]

def fixtures_report():
    from s11_deck_cases import fixtures
    from poketcgsim.agents.selective.policy import choose
    from poketcgsim.agents.selective.config import SelectiveConfig
    rows=[];times=[]
    for label,deck,state in fixtures():
        obs=agent_observation(state,state.current,());before=choose(obs,deck,101,SelectiveConfig(milliseconds=0))
        for _ in range(10):
            start=perf_counter();report=analyze(obs,deck);times.append(1000*(perf_counter()-start))
        assert parse(document(report))==report
        after=choose(obs,deck,101,SelectiveConfig(milliseconds=0))
        assert before.selected.action==after.selected.action and before.candidates==after.candidates
        rows.append({'fixture':label,'deck':deck,'plans':len(report['plans']),
            'conditional_only':all(p['conditional'] and not p['certified_win'] for p in report['plans']),
            'two_attack_plans':sum(p['attack_opportunities']==2 for p in report['plans']),
            'distinct_target_plans':sum(len(p['legs'])==2 for p in report['plans']),
            'D1_action_preserved':True})
    times.sort()
    result={'schema':'s11-j3-shadow-1','planner_fingerprint':fingerprint(),'new_strength_games':0,'reused_J2_fixtures':5,
        'analysis_calls':len(times),'analysis_ms':{'mean':mean(times),'median':median(times),'p95':times[int(.95*(len(times)-1))],'max':max(times)},
        'cases':rows,'inherited_match_budget_seconds':1715.17,'functional_validation_reserved_seconds':300,
        'conservative_total_budget_seconds':2015.17,'match_budget_cap_seconds':3600,
        'limits':['Shadow only, no action changes','No strength improvement measured','No opponent hidden-response search','No executable multi-turn certificate']}
    write_json(ROOT/'benchmarks/S11_STRATEGIC_RESULTS.json',result)
    print(json.dumps(result,ensure_ascii=False,indent=2))

def replay_report(path,output):
    from poketcgsim.replay.history import ReplayHistory
    history=ReplayHistory.load(path);entries=history.path[:history.position+1]
    if len(entries)<2 or entries[-1].action is None:raise ValueError('Select a replay position after an action')
    actor=entries[-1].action.actor;deck=history.decks[actor]['deck_id'];previous=None
    cutoff=entries[-2].state.turn-4
    for index,item in enumerate(entries):
        if not index or item.action is None or item.action.actor!=actor or entries[index-1].state.turn<cutoff:continue
        previous=analyze(agent_observation(entries[index-1].state,actor,entries[:index]),deck,previous)
    if previous is None:raise ValueError('No actor observation at this position')
    output=Path(output).resolve()
    if not output.is_relative_to((ROOT/'data/strategy_analysis').resolve()):raise ValueError('Private analysis output must stay under ignored PokeTCGSim/data/strategy_analysis')
    write_json(output,document(previous));print('Private J3 analysis saved; no new games.')

def main():
    p=argparse.ArgumentParser();p.add_argument('--replay');p.add_argument('--output',default=str(ROOT/'data/strategy_analysis/latest.json'))
    p.add_argument('--acknowledge-private-data',action='store_true');args=p.parse_args()
    if args.replay:
        if not args.acknowledge_private_data:p.error('Replay analysis may contain private data; use --acknowledge-private-data and keep output local')
        replay_report(args.replay,args.output)
    else:fixtures_report()

if __name__=='__main__':
    sys.path.insert(0,str(ROOT/'tests'));main()
