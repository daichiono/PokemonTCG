from copy import deepcopy
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

from poketcgsim.agents import evaluation, policy
from poketcgsim.agents.ablation import policy as ablation
from poketcgsim.agents.observation import agent_observation
from poketcgsim.agents.tactical.policy import config as h_config, choose as h_choose, version_for
from poketcgsim.agents.versions import CURRENT
from poketcgsim.replay.history import ReplayHistory
from poketcgsim.ui.session import ManualMatch
from test_s5 import SNAPSHOT, scenario


class AblationTests(unittest.TestCase):
    def test_all_zero_and_full_match_on_real_color_and_retreat_actions(self):
        match = scenario(('rayquaza', 'lucario'), ({'active': ['50396'], 'energy': ['50609','50609'],
            'bench': [['48543']], 'hand': ['50610']}, {'active': ['43761']}))
        obs = agent_observation(match._state, 0)
        self.assertEqual(ablation.choose(obs, 'rayquaza', 'deck', 1, ablation.settings(CURRENT, 0)), policy.choose(obs, 'rayquaza', 'deck', 1))
        self.assertEqual(ablation.choose(obs, 'rayquaza', 'deck', 1, ablation.settings(CURRENT, 100)), h_choose(obs, 'rayquaza', 'deck', 1, h_config(CURRENT)))
        self.assertEqual(version_for(CURRENT), 's11h-c2ce41363bbef6d3')

    def test_negative_unknown_and_noninteger_multipliers_rejected(self):
        for value in (-1, 151, 1.5, True):
            with self.assertRaises(ValueError): ablation.settings(CURRENT, value)
        with self.assertRaises(ValueError): ablation.settings(CURRENT, overrides={'unknown': 0})
        settings = ablation.settings(CURRENT, 25)
        self.assertEqual(set(settings['multipliers']), set(ablation.CODES))
        for code in ablation.CODES:
            self.assertEqual(ablation.settings(CURRENT, 0, {code:150})['multipliers'][code], 150)

    def test_immutable_registration_and_caller_copy(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(evaluation, 'DIRECTORY', Path(directory)):
            ablation.load.cache_clear()
            d = ablation.settings(CURRENT, 50)
            v = ablation.register(d)
            self.assertEqual(ablation.load(v), d)
            changed = ablation.load(v); changed['multipliers']['post_energy'] = -1
            self.assertEqual(ablation.load(v), d)
            p = Path(directory)/f'{v}.json'
            bad = json.loads(p.read_text(encoding='utf-8')); bad['settings']['multipliers']['post_energy'] = 25
            p.write_text(json.dumps(bad), encoding='utf-8'); ablation.load.cache_clear()
            with self.assertRaises(ValueError): ablation.load(v)
            ablation.load.cache_clear()

    def test_h_safety_guards_are_not_disabled_at_zero(self):
        match = scenario(('lucario', 'rayquaza'), ({'active': ['43761','50912'], 'bench': [['45893','46726']]}, {'active': ['50396']}))
        obs = agent_observation(match._state, 0)
        bomb = next(a for a in obs['actions'] if a.kind == 'bomb')
        end = next(a for a in obs['actions'] if a.kind == 'end_turn')
        original = policy.Decision(0, (policy.Evaluation(bomb, (policy.Factor('knockout',1000), policy.Factor('risk',-900))), policy.Evaluation(end, (policy.Factor('base',0),))))
        with patch.object(ablation, 'base_decision', return_value=original):
            self.assertEqual(ablation.choose(obs, 'lucario', 'deck', 1, ablation.settings(CURRENT,0)).selected.action, end)

    def test_new_version_replay_and_retained_h_load(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(evaluation, 'DIRECTORY', Path(directory)):
            ablation.load.cache_clear()
            v = ablation.register(ablation.settings(CURRENT, 50))
            match = ManualMatch(SNAPSHOT, ('rayquaza','lucario'), 815000, controllers=('ai','ai'), policy=v)
            for _ in range(25):
                if match.can_ai_step: match.ai_step()
            replay = ReplayHistory.from_document(match.history.document())
            self.assertEqual(replay.current.hash, match.history.current.hash)
            ablation.load.cache_clear()

    def test_i1_batch_resume_parallel_and_source_mismatch(self):
        from poketcgsim.simulation.batch import BatchConfig, run_batch, identity, compatible_identity
        version = ablation.register(ablation.settings(CURRENT,50))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'resume.ptcgbatch.sqlite3'
            fresh = Path(folder)/'parallel.ptcgbatch.sqlite3'
            cfg = BatchConfig(2, (('rayquaza','lucario'),), (version,CURRENT), seed=815001)
            first = run_batch(SNAPSHOT,cfg,path,workers=1,invocation_limit=1)
            self.assertEqual(first['processed'],1)
            resumed = run_batch(SNAPSHOT,cfg,path,workers=2,chunk_size=1)
            self.assertEqual(resumed['processed'],2)
            run_batch(SNAPSHOT,cfg,fresh,workers=2,chunk_size=1)
            def hashes(p):
                with closing(sqlite3.connect(p)) as db:
                    return [json.loads(r[0])['state_hash'] for r in db.execute('select report from results order by id')]
            self.assertEqual(hashes(path),hashes(fresh))
            ident=identity(SNAPSHOT,cfg); changed=deepcopy(ident)
            changed['sources']['agents/ablation/policy.py']='tampered'
            self.assertFalse(compatible_identity(changed,ident))

    def test_comparison_clusters_games_by_seed(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
        from s11_ablation_analysis import comparison
        candidate,control=[],[]
        for seed in (1,2):
            for first in (0,1):
                r={'opponent':CURRENT,'decks':['rayquaza','lucario'],'seed':seed,'first':first,'side':0,'completed':True}
                candidate.append({**r,'winner':0 if seed==1 else 1})
                control.append({**r,'winner':first})
        stats=comparison(candidate,control)['all']
        self.assertEqual(stats['seed_blocks'],2)
        self.assertEqual(stats['games'],4)
        self.assertEqual(stats['delta'],0)
        self.assertEqual(stats['delta_95_seed_bootstrap'],[-.5,.5])


if __name__ == '__main__':
    unittest.main()
