"""Curated observed positions, not raw private replays or solved-game labels."""
import argparse
from dataclasses import replace
from pathlib import Path
import sys

from poketcgsim.agents.planner.adapter import observe_planner, PlannerEntry
from poketcgsim.agents.planner.config import PlannerConfig
from poketcgsim.agents.planner.policy import choose
from poketcgsim.agents.optimize import write_json
from poketcgsim.rules.engine import apply_action
from poketcgsim.simulation.headless import PreparedDecks,run_headless
from poketcgsim.storage.snapshot import DEFAULT_SCHEMAS
from poketcgsim.ui.session import ACTION_NAMES
from s11_planner_study import ROOT,BENCH,DECKS,snapshot,read


def fixtures():
    sys.path.insert(0,str(ROOT/'tests'))
    from test_s5 import scenario
    water=scenario(('water','rayquaza'),({'active':['46705','48932'],'hand':['47905']},{'active':['50396']}))._state
    protection=scenario(('rayquaza','lucario'),({'active':['50396'],'energy':['50609','50609'],
        'damage':270,'bench':[['48543']]},{'active':['43263'],'energy':['50752','50752','50752']}))._state
    evolve=scenario(('lucario','rayquaza'),({'active':['43761'],'energy':['50752'],
        'hand':['50912','50752']},{'active':['50396'],'damage':200}))._state
    flame=scenario(('rayquaza','lucario'),({'active':['50396'],'energy':['50609','50610'],
        'bench':[['48543']],'hand':['50609','50609','50609']},{'active':['43761','50912'],'damage':80}))._state
    bomb=scenario(('lucario','rayquaza'),({'active':['43761','50912'],'bench':[['45893','46726']]},
        {'active':['50396'],'damage':250}))._state
    draw=scenario(('dragapult','rayquaza'),({'active':['46779','46780']},{'active':['50396']}))._state
    followup=scenario(('lucario','rayquaza'),({'active':['43263'],'energy':['50752'],
        'bench':[['43761','50912']],'hand':['50752']},{'active':['50396']}))._state
    return [('public-protection','rayquaza',protection,'public lethal threat retreat is an estimate, not a solved strategy'),
        ('attach-attack','water',water,'two-action legal route'),
        ('evolve-attach-win','lucario',evolve,'ordering determined by engine legality'),
        ('acceleration-win','rayquaza',flame,'known attachment and acceleration combine into a public win'),
        ('ability-win','lucario',bomb,'public forced prize counts; no unknown prize identities used'),
        ('unknown-draw','dragapult',draw,'conditional acquisition; replan after actual result'),
        ('goal-maintenance','water',water,'same attack goal across successive actual observations'),
        ('followup-before-weak-attack','lucario',followup,'tactical hypothesis: developing a main attacker can outweigh a token attack'),
        ('node-fallback','water',water,'deliberate one-transition budget; legal auxiliary fallback'),
        ('sampler-fallback','water',water,'deliberately missing reconstruction adapter')]


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--evaluator',required=True)
    parser.add_argument('--functional-only',action='store_true');args=parser.parse_args()
    config=PlannerConfig(args.evaluator)
    metadata={f"official:{c['official_id']}":c for c in read(DEFAULT_SCHEMAS.parent/'rules/official-card-metadata.json')['cards']}
    def describe(obs):
        def card(c):
            d=obs['visible_definitions'].get(c)
            return metadata.get(d.id,{}).get('name',d.id) if d else '未確認'
        def field(p):
            return {'pokemon':card(p.stack[-1]),'damage':p.damage,'energy':[card(c) for c in p.attached]} if p else None
        actor=obs['player']
        return {'turn':obs['turn'],'phase':obs['phase'],'actor':actor,
            'own_active':field(obs['players'][actor]['active']),
            'own_bench':[field(p) for p in obs['players'][actor]['bench']],
            'own_hand':[card(c) for c in obs['players'][actor]['hand']],
            'opponent_active':field(obs['players'][1-actor]['active']),
            'opponent_bench':[field(p) for p in obs['players'][1-actor]['bench']],
            'opponent_hand_count':obs['players'][1-actor]['hand_count'],
            'opponent_hand':None,'prize_identities':None}
    outputs=[]
    for label,deck,state,meaning in fixtures():
        initial=state; entries=[PlannerEntry(state,None,())]; rows=[]
        budget=replace(config,steps=1) if label=='node-fallback' else config
        for step in range(2 if label in ('goal-maintenance','unknown-draw') else 1):
            obs=observe_planner(state,state.current,tuple(entries))
            if label=='sampler-fallback': obs.pop('_search_sample')
            d=choose(obs,deck,1000042,budget)
            after,events=apply_action(state,d.selected.action)
            rows.append({'observed':describe(obs),'decision':d.planner,'selected':d.selected.action.kind,
                'auxiliary_selected_score':d.selected.score,'actual_after_phase':after.phase,'actual_winner':after.winner,
                'public_events':[e.kind for e in events if e.kind in ('knockout','damage','damage_counters','draw','attach')]})
            entries.append(PlannerEntry(after,d.selected.action,events,d)); state=after
            if state.phase=='finished' or state.current!=initial.current or state.turn!=initial.turn: break
        outputs.append({'label':label,'deck':deck,'interpretation':meaning,'steps':rows})
    # Reuse G's exact old trajectory, evaluating the candidate only at Step10.
    g=read(BENCH/'s11-g-diagnosis-results.json')
    source=next(s for s in g['replays'] if s['deck']=='rayquaza')
    report=read(ROOT/source['private_trace'])['saved_report']; history=[]; row=[]
    def inspect(before,d,obs,after,events):
        if not history: history.append(PlannerEntry(before,None,()))
        if before.step==10 and before.current==source['side']:
            permitted=observe_planner(before,before.current,tuple(history)); permitted['known_top']=obs.get('known_top',())
            planned=choose(permitted,'rayquaza',report['ai_seed'],config)
            row.append({'observed':describe(permitted),'decision':planned.planner,'selected':planned.selected.action.kind,
                'auxiliary_selected_score':planned.selected.score,'actual_after_phase':None,'actual_winner':None,
                'public_events':[]})
        history.append(PlannerEntry(after,d.selected.action,events,d))
    replay=run_headless(PreparedDecks(snapshot(),DECKS),tuple(report['decks']),tuple(report['versions']),
        report['seed'],report['first'],ai_seed=report['ai_seed'],on_decision=inspect)
    if replay['state_hash']!=source['state_hash'] or len(row)!=1: raise ValueError('G trajectory/Step10 differs')
    outputs.insert(0,{'label':'G-rayquaza-step10','deck':'rayquaza','interpretation':'original trajectory observation; tactical hypothesis, not proof of a better game outcome','steps':row})
    result={'schema':'s11-j1-cases-1','evaluator':args.evaluator,'config':config.__dict__,
        'cases':outputs,'g_source_replay_hash_matches':True,'new_strength_games':0}
    destination=ROOT/'data/batch_runs/s11-j1-functional-cases' if args.functional_only else BENCH
    destination.mkdir(parents=True,exist_ok=True)
    write_json(destination/'s11-j1-cases.json',result)
    import json
    lines=['# S11-J1：レビュー用の計画例','',
        '合成した実カード局面と保存済みGの1敗戦を使用する。相手の非公開手札・サイドは表示しない。サイド取得後のカード内容は未知として止めるが、強制取得枚数だけで決まる勝利は共有エンジンで検証する。各判断は予定列の先頭1手だけ実行する。戦術上の最適解とは断定しない。','']
    for number,case in enumerate(outputs,1):
        lines+=['## '+str(number)+'. '+case['label'],'',case['interpretation'],'']
        for index,step in enumerate(case['steps']):
            r=step['decision']; goal=r.get('goal') or {}
            lines+=['### 観測 '+str(index+1),'',
                '盤面・本人手札（観測可能な範囲）：','',
                '```json',json.dumps(step['observed'],ensure_ascii=False,indent=2),'```','',
                '目標：'+goal.get('name','補助評価器へフォールバック'),
                '必要条件：'+json.dumps(r.get('missing',{}),ensure_ascii=False),
                '予定行動：'+' → '.join('P'+str(a['actor']+1)+' '+ACTION_NAMES.get(a['kind'],a['kind']) for a in r['plan']),
                '計画種別：'+('条件付き・未知の観測後は再計画' if r['conditional'] else '合法経路を検証'),
                '実行：'+ACTION_NAMES.get(step['selected'],step['selected'])+'／実行後phase：'+str(step['actual_after_phase']),
                '目標維持・変更理由：'+str(r['change_reason']),
                '失敗・fallback：'+str(r['failure'])+'／'+str(r['fallback']),
                f"探索{r['nodes']}ノード、判断{1000*r['seconds']:.2f}ms。",'']
    document=(destination/'S11_TACTICAL_PLANNER_CASES.md' if args.functional_only else ROOT/'docs/S11_TACTICAL_PLANNER_CASES.md')
    document.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    print('CASES',len(outputs),'G hash verified; only one reused old game, no new strength seeds')


if __name__=='__main__': main()
