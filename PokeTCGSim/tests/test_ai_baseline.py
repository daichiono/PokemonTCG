import unittest
import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path

from poketcgsim.agents.baselines.s6_heuristic_1 import observation, policy
from poketcgsim.agents.baselines.s6_heuristic_1.run import run_baseline
from poketcgsim.agents.policy import AI_VERSION
from poketcgsim.simulation.ai_match import run_ai_match
from poketcgsim.replay.snapshot import state_hash
from test_s5 import SNAPSHOT


class BaselineTests(unittest.TestCase):
    def test_frozen_sources(self):
        for module, digest in ((policy, '2e5c42f172d181c0139a25e2a709da96fd7a225741e0683350fd25bd5cdd2ea0'),
                               (observation, '31558fc66a03a33090f797b15590da3ad9d3eb8e6299c0bdcb270413128f3ca8')):
            self.assertEqual(sha256(Path(module.__file__).read_bytes()).hexdigest(), digest)

    def test_frozen_policy_shared_engine_and_reproducibility(self):
        decks = ('rayquaza', 'dragapult')
        def audit(before, decision, obs, after, events):
            self.assertIn(decision.selected.action, obs['actions'])
            self.assertIsNone(obs['players'][1-before.current]['hand'])
            self.assertNotIn('rng', obs)
            self.assertEqual(after.step, before.step+1)
        first = run_baseline(SNAPSHOT, decks, 42, 0, on_decision=audit)
        second = run_baseline(SNAPSHOT, decks, 42, 0)
        self.assertTrue(first['completed'])
        self.assertEqual(first['state_hash'], second['state_hash'])
        self.assertEqual(first['steps'], second['steps'])
        if AI_VERSION == policy.AI_VERSION:
            _, existing = run_ai_match(SNAPSHOT, decks, seed=42, first=0)
            self.assertEqual(first['state_hash'], existing['state_hash'])
            self.assertEqual(first['winner'], existing['winner'])

    def test_recorded_problem_candidates_reproduce(self):
        report = json.loads((Path(__file__).resolve().parents[1] / 'benchmarks/s6-baseline-results.json').read_text(encoding='utf-8'))
        for category, case in report['problem_candidates'].items():
            with self.subTest(category=category):
                found = []

                def audit(before, decision, obs, after, events):
                    if before.step != case['step_before_action']:
                        return
                    # The frozen S6 fixture includes rule revision 2 in its hash.
                    # Compare the complete board/RNG to it with only that marker
                    # restored; production loaders still reject revision 2.
                    self.assertEqual(state_hash(replace(before, definition_revision='2')), case['state_hash'])
                    self.assertEqual(decision.selected.action.kind, case['selected']['kind'])
                    self.assertEqual(decision.selected.score, case['selected']['score'])
                    self.assertIn(decision.selected.action, obs['actions'])
                    found.append(True)

                result = run_baseline(SNAPSHOT, tuple(case['decks']), case['seed'], case['first'], on_decision=audit)
                self.assertTrue(result['completed'])
                self.assertEqual(found, [True])
