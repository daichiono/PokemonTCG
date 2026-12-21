import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from random import Random
from unittest.mock import patch

from poketcgsim.agents import evaluation, policy
from poketcgsim.agents.observation import agent_observation
from poketcgsim.agents.optimize import (OptimizationConfig, SeedRange, compare_results, read_config, run_optimization, run_composition)
from poketcgsim.agents.versions import CURRENT, BASELINE, available_versions, choose_version
from poketcgsim.simulation.headless import PreparedDecks, run_headless
from poketcgsim.ui.session import ManualMatch
from test_s5 import SNAPSHOT, scenario


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.directory = Path(self.folder.name)/'versions'
        self.patcher = patch.object(evaluation, 'DIRECTORY', self.directory)
        self.patcher.start()
        evaluation.cached_parameters.cache_clear()

    def tearDown(self):
        evaluation.cached_parameters.cache_clear()
        self.patcher.stop()
        self.folder.cleanup()

    def test_neutral_matches_approved_policy_and_factor_weights(self):
        match = scenario(('dragapult', 'rayquaza'), ({'active': ['46662'], 'bench': [['46779', '46780']], 'hand': ['50609', '48307']}, {'active': ['50396']}))
        observation = agent_observation(match._state, 0)
        neutral = evaluation.default_parameters()
        self.assertEqual(evaluation.choose_weighted(observation, 'dragapult', 'deck', 11, neutral), policy.choose(observation, 'dragapult', 'deck', 11))
        neutral['common']['turns_to_attack'] = 100
        neutral['decks']['dragapult'] = {'turns_to_attack': 125, 'energy': 150}
        decision = evaluation.choose_weighted(observation, 'dragapult', 'deck', 11, neutral)
        self.assertTrue(any(f.code == 'turns_to_attack' for c in decision.candidates for f in c.factors))
        self.assertEqual(evaluation.effective_weights(neutral, 'dragapult')['energy'], 150)
        self.assertEqual(evaluation.effective_weights(neutral, 'rayquaza')['energy'], 100)
        self.assertIn(decision.selected.action, observation['actions'])
        # Hidden permutations and future RNG have no effect on the observation
        # or the weighted evaluation.
        original = match._state
        other = original.players[1]
        changed = original.board(1, replace(other, deck=tuple(reversed(other.deck)), prizes=tuple(reversed(other.prizes))))
        changed = replace(changed, rng=Random(912).getstate())
        self.assertEqual(decision, evaluation.choose_weighted(agent_observation(changed, 0), 'dragapult', 'deck', 11, neutral))

    def test_version_validation_replay_and_neutral_headless(self):
        neutral = evaluation.default_parameters()
        version = evaluation.register_parameters(neutral)
        self.assertEqual(version, evaluation.register_parameters(neutral))
        self.assertIn(version, available_versions())
        decks = ('rayquaza', 'dragapult')
        prepared = PreparedDecks(SNAPSHOT, decks)
        original = run_headless(prepared, decks, (CURRENT, CURRENT), 42, 0)
        weighted = run_headless(prepared, decks, (version, version), 42, 0)
        self.assertEqual((original['state_hash'], original['winner']), (weighted['state_hash'], weighted['winner']))
        tuned = evaluation.default_parameters()
        tuned['common']['tempo'] = 150
        candidate = evaluation.register_parameters(tuned)
        match = ManualMatch(SNAPSHOT, decks, 42, controllers=('ai', 'ai'), policy=candidate)
        for _ in range(15):
            if match.can_ai_step:
                match.ai_step()
        replay = Path(self.folder.name)/'candidate.ptcgreplay.json'
        match.save_replay(replay)
        restored = ManualMatch.from_replay(replay)
        self.assertEqual(restored.history.ai_version, candidate)
        self.assertEqual(restored.history.current.hash, match.history.current.hash)
        self.assertEqual(restored.policy, candidate)
        document = evaluation.load_version(candidate)
        document['parameters']['common']['tempo'] = 175
        (self.directory/f'{candidate}.json').write_text(json.dumps(document), encoding='utf-8')
        with self.assertRaises(ValueError):
            evaluation.load_version(candidate)
        for invalid in (-1, 999, True, 1.5):
            parameters = evaluation.default_parameters()
            parameters['common']['draw'] = invalid
            with self.assertRaises(ValueError):
                evaluation.validate_parameters(parameters)

    def test_seed_split_and_paired_conditions(self):
        with self.assertRaises(ValueError):
            OptimizationConfig(train=SeedRange(1, 5), validation=SeedRange(5, 2)).validate()
        config = OptimizationConfig()
        config.validate()
        self.assertFalse(config.train.values() & config.validation.values())
        left = {'records': [{'opponent': CURRENT, 'decks': ['water', 'water'], 'seed': 1, 'first': 0, 'side': 0, 'completed': True, 'winner': 0}]}
        right = {'records': [{**left['records'][0], 'winner': 1}]}
        comparison = compare_results(left, right)
        self.assertEqual(comparison['win_rate_delta'], 1)
        self.assertIsNone(comparison['paired_seed_bootstrap_95'])
        right['records'][0]['seed'] = 2
        with self.assertRaises(ValueError):
            compare_results(left, right)

    def test_optimizer_checkpoint_resume_and_independent_final(self):
        directory = Path(self.folder.name)/'run'
        config = OptimizationConfig(SeedRange(400, 1), SeedRange(500, 1), SeedRange(600, 2),
                                    trials=2, generation_size=1, optimizer_seed=17, pairs=(('water', 'water'),))
        paused = run_optimization(SNAPSHOT, directory, config, workers=1, trial_limit=1)
        self.assertEqual(paused['status'], 'paused')
        self.assertEqual(len(paused['trials']), 1)
        self.assertEqual(read_config(directory), config)
        prior_version = paused['trials'][0]['version']
        finished = run_optimization(SNAPSHOT, directory, config, workers=1)
        self.assertEqual(finished['status'], 'finished')
        self.assertEqual(finished['trials'][0]['version'], prior_version)
        self.assertEqual(finished['trials'][1]['parent'], prior_version)
        self.assertEqual(finished['final']['version'], finished['selected'])
        self.assertFalse(finished['decision']['formal_adoption'])
        self.assertEqual(finished['final']['summary']['overall']['games'], 16)
        self.assertEqual(finished['final']['summary']['overall']['incomplete'], 0)
        state = json.loads((directory/'optimization-state.json').read_text(encoding='utf-8'))
        self.assertEqual({r['seed'] for r in state['training_control']['records']}, {400})
        self.assertEqual({r['seed'] for r in state['validation_control']['records']}, {500})
        self.assertEqual({r['seed'] for r in state['final_control']['records']}, {600, 601})
        self.assertEqual(run_optimization(SNAPSHOT, directory, config, workers=1), finished)
        with self.assertRaises(ValueError):
            run_composition(SNAPSHOT, directory, Path(self.folder.name)/'overlap', SeedRange(500, 1), SeedRange(800, 1), workers=1)
        composed = run_composition(SNAPSHOT, directory, Path(self.folder.name)/'composition', SeedRange(700, 1), SeedRange(800, 1), workers=1)
        self.assertEqual(composed['status'], 'finished')
        self.assertEqual(composed['settings']['validation']['start'], 700)
        self.assertEqual(composed['settings']['final']['start'], 800)
        self.assertEqual(composed['final']['summary']['overall']['games'], 8)
        self.assertFalse(composed['decision']['formal_adoption'])
