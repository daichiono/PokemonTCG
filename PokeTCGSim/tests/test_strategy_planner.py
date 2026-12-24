from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from random import Random
import sys,unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from s11_deck_cases import fixtures
from test_s5 import scenario,SNAPSHOT
from poketcgsim.agents.observation import agent_observation
from poketcgsim.agents.strategy_planner.plans import analyze,replan,fingerprint
from poketcgsim.agents.strategy_planner.storage import document,parse
from poketcgsim.agents.strategy_planner.session import analyze_session
from poketcgsim.replay.snapshot import state_hash

class StrategyPlannerTests(unittest.TestCase):
    def observation(self):
        state=scenario(('lucario','rayquaza'),({'active':['43761','50912'],'energy':['50752','50752']},{'active':['50396'],'bench':[['48543']]}))._state
        return state,agent_observation(state,0,())
    def test_two_hit_target_and_two_distinct_prize_targets_are_separate(self):
        state,obs=self.observation();report=analyze(obs,'lucario')
        self.assertTrue(any(len(p['legs'])==1 and p['legs'][0]['attacks']==2 for p in report['plans']))
        foe=state.players[1];state=state.board(1,replace(foe,active=replace(foe.active,damage=160),bench=tuple(replace(p,damage=160) for p in foe.bench)))
        report=analyze(agent_observation(state,0,()),'lucario')
        self.assertTrue(any(len(p['legs'])==2 and p['legs'][0]['target']!=p['legs'][1]['target'] for p in report['plans']))
        self.assertTrue(all(p['attack_opportunities']<=2 for p in report['plans']))
    def test_five_existing_fixtures_are_reused_without_changing_states(self):
        for _,deck,state in fixtures():
            before=state_hash(state);obs=agent_observation(state,state.current,());report=analyze(obs,deck)
            self.assertEqual(state_hash(state),before);self.assertFalse(report['action_override']);self.assertLessEqual(len(report['plans']),12)
            for p in report['plans']:
                self.assertTrue(p['conditional']);self.assertFalse(p['certified_win'])
                self.assertTrue(all(leg['conditions'] for leg in p['legs']))
    def test_opponent_unknown_hand_deck_prizes_rng_and_sampler_never_enter_plans(self):
        state,obs=self.observation();other=state.players[1]
        changed=state.board(1,replace(other,hand=tuple(reversed(other.hand)),deck=tuple(reversed(other.deck)),prizes=tuple(reversed(other.prizes))))
        changed=replace(changed,rng=Random(2001).getstate())
        hidden=agent_observation(changed,0,());hidden['_search_sample']=lambda seed:(_ for _ in ()).throw(AssertionError('sampler must not run'))
        self.assertEqual(analyze(obs,'lucario'),analyze(hidden,'lucario'))
    def test_reply_three_prize_attacker_can_lose_race(self):
        state,obs=self.observation();foe=state.players[1]
        # Test the explicit exchange scenario independently of whether public energy is ready.
        state=state.board(1,replace(foe,prizes=foe.prizes[:2]))
        report=analyze(agent_observation(state,0,()),'lucario')
        self.assertTrue(report['plans']);self.assertTrue(all(p['reply_scenario']['loses_if_knocked_out'] for p in report['plans']))
        self.assertTrue(all(p['reply_scenario']['prizes_given_if_knocked_out']==3 for p in report['plans']))
    def test_target_disappearance_is_not_automatically_an_achieved_ko(self):
        _,obs=self.observation();old=analyze(obs,'lucario');now=deepcopy(old['observed']);target=old['selected']['legs'][0]['target'];del now['opponent'][target]
        self.assertEqual(replan(old,now,None)['status'],'invalidated_target_without_prize_evidence')
        now['own_prizes']-=1;result=replan(old,now,None)
        self.assertEqual(result['status'],'observed_progress_replan');self.assertIn('not attributed',result['causality'])
    def test_attacker_loss_energy_change_horizon_and_rewind_replan(self):
        _,obs=self.observation();old=analyze(obs,'lucario');now=deepcopy(old['observed']);attacker=old['selected']['legs'][0]['attacker']
        del now['own'][attacker];self.assertEqual(replan(old,now,None)['status'],'invalidated_attacker')
        now=deepcopy(old['observed']);now['own'][attacker]['energy']=[];self.assertEqual(replan(old,now,None)['status'],'replanned_board_or_resources')
        now=deepcopy(old['observed']);now['turn']+=4;self.assertEqual(replan(old,now,None)['status'],'expired_horizon')
        now['turn']=old['observed']['turn']-1;self.assertEqual(replan(old,now,None)['status'],'invalidated_rewind')
    def test_continuation_does_not_extend_episode_forever(self):
        _,obs=self.observation();old=analyze(obs,'lucario');later=deepcopy(obs);later['turn']+=2
        continued=analyze(later,'lucario',old);self.assertEqual(continued['episode_start_turn'],old['episode_start_turn'])
        later['turn']+=2;expired=analyze(later,'lucario',continued);self.assertEqual(expired['replan']['status'],'expired_horizon')
    def test_storage_roundtrip_and_tamper_or_source_change_rejected(self):
        _,obs=self.observation();report=analyze(obs,'lucario');raw=document(report);self.assertEqual(parse(raw),report)
        bad=deepcopy(raw);bad['report']['action_override']=True
        with self.assertRaises(ValueError):parse(bad)
        bad=deepcopy(raw);bad['planner_fingerprint']='changed'
        with self.assertRaises(ValueError):parse(bad)
        self.assertTrue(fingerprint().startswith('sha256:'))
    def test_full_info_session_gate_and_replay_use_same_observations(self):
        from poketcgsim.ui.session import ManualMatch
        from poketcgsim.replay.history import ReplayHistory
        match=ManualMatch(SNAPSHOT,('water','rayquaza'),1644200,controllers=('ai','ai'),policy='s6-heuristic-2')
        for _ in range(6):
            if match.can_ai_step:match.ai_step()
        self.assertIsNone(analyze_session(match));match.set_full_info(True)
        before=match.history.document();report=analyze_session(match)
        self.assertIsNotNone(report);self.assertEqual(before,match.history.document())
        restored=ReplayHistory.from_document(before);match.history=restored
        self.assertEqual(analyze_session(match),report)
    def test_renderer_labels_conditional_no_plan_and_no_guaranteed_win(self):
        from poketcgsim.ui.strategy_plan_text import report_text
        _,obs=self.observation();report=analyze(obs,'lucario');text=report_text(report,obs,{})
        self.assertIn('採用行動は変更しません',text);self.assertIn('勝利証明ではありません',text)
        report['plans']=[];self.assertIn('必敗は同義ではありません',report_text(report,obs,{}))

    def test_private_replay_cli_roundtrip_and_output_boundary(self):
        import json,tempfile
        from poketcgsim.ui.session import ManualMatch
        from s11_strategy_analyze import replay_report
        directory=Path(__file__).resolve().parents[1]/'data/strategy_analysis';directory.mkdir(parents=True,exist_ok=True)
        match=ManualMatch(SNAPSHOT,('water','rayquaza'),1644200,controllers=('ai','ai'),policy='s6-heuristic-2')
        for _ in range(6):
            if match.can_ai_step:match.ai_step()
        with tempfile.TemporaryDirectory(dir=directory) as temp:
            source=Path(temp)/'sample.ptcgreplay.json';output=Path(temp)/'analysis.json';match.history.save(source)
            replay_report(source,output);self.assertFalse(parse(json.loads(output.read_text(encoding='utf-8')))['action_override'])
            with self.assertRaises(ValueError):replay_report(source,Path(temp).parents[2]/'unsafe.json')

    def test_gui_private_dialog_is_gated_and_renders_at_both_desktop_sizes(self):
        import tempfile
        from unittest.mock import patch
        from PySide6.QtWidgets import QApplication,QDialog,QPlainTextEdit
        from poketcgsim.ui.desktop import MatchWindow
        from poketcgsim.ui.session import ManualMatch
        app=QApplication.instance() or QApplication([])
        match=ManualMatch(SNAPSHOT,('water','rayquaza'),1644200,controllers=('ai','ai'),policy='s6-heuristic-2')
        for _ in range(6):
            if match.can_ai_step:match.ai_step()
        seen=[]
        def inspect(dialog):
            dialog.show();app.processEvents();text=dialog.findChild(QPlainTextEdit).toPlainText();seen.append(text)
            self.assertIn('勝利証明ではありません',text);dialog.close();return 0
        with tempfile.TemporaryDirectory() as temp:
            window=MatchWindow(SNAPSHOT,temp);window.images.online=False;window.session=match
            try:
                with patch.object(QDialog,'exec',inspect):
                    window.show_strategy_plan();self.assertEqual(seen,[])
                    match.set_full_info(True)
                    for width,height in ((1280,720),(1440,900)):
                        window.resize(width,height);window.show();app.processEvents();window.show_strategy_plan()
                self.assertEqual(len(seen),2)
            finally:window.close()

if __name__=='__main__':unittest.main()
