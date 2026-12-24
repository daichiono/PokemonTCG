"""S12 experiment accounting: placement balance and unscored incomplete games."""
from collections import Counter
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'benchmarks'))
from s12_screening import aliases, CANDIDATES, PAIRS, BatchConfig
from s12_screening_report import summary, paired


class S12ScreeningTests(unittest.TestCase):
    def test_reuse_preserves_all_15_matchups_start_orders_and_roles(self):
        cells = aliases()
        self.assertEqual(len(cells), 32)
        self.assertEqual(len(PAIRS), 15)
        self.assertEqual(sum(a == b for a, b in PAIRS), 5)
        physical = set(); virtual = set(); first = Counter(); decks = Counter()
        for name, cell in cells.items():
            config = BatchConfig(120, PAIRS, cell['versions'], 3144000)
            for index in range(config.total):
                _, pair, seed, starter = config.job(index)
                physical.add((config.versions, pair, seed, starter))
                for view in cell['views']:
                    role, opponent, side = view['candidate'], view['opponent'], view['side']
                    self.assertEqual(config.versions[side], CANDIDATES[role])
                    self.assertEqual(config.versions[1-side], CANDIDATES[opponent])
                    key = role, opponent, side, pair, seed, starter
                    self.assertNotIn(key, virtual)
                    virtual.add(key)
                    first[role, starter == side] += 1
                    decks[role, pair[side]] += 1
        self.assertEqual(len(physical), 3840)
        self.assertEqual(len(virtual), 5760)
        for role in CANDIDATES:
            self.assertEqual(first[role, True], 480)
            self.assertEqual(first[role, False], 480)
            self.assertEqual({n for (r, _), n in decks.items() if r == role}, {192})

    def row(self, seed, winner=0, completed=True):
        return {'opponent': 'A', 'side': 0, 'report': {'completed': completed, 'winner': winner,
                'decks': ['water', 'slowking'], 'seed': seed, 'first': 0}}

    def test_step_limit_is_not_a_draw_loss_or_completed_denominator(self):
        result = summary([self.row(1), self.row(2, None), self.row(3, None, False)])
        self.assertEqual((result['wins'], result['losses'], result['draws'], result['incomplete']), (1, 0, 1, 1))
        self.assertEqual(result['completed_views'], 2)
        self.assertEqual(result['score_rate'], .75)
        self.assertEqual(result['score_bounds_unresolved_incomplete'], [.5, 5/6])

    def test_paired_mask_keeps_unresolved_bounds_instead_of_imputation(self):
        left = [self.row(1), self.row(2, None, False)]
        right = [self.row(1, None), self.row(2, 1)]
        result = paired(left, right)
        self.assertEqual(result['jointly_completed_views'], 1)
        self.assertEqual(result['unscored_pairs'], 1)
        self.assertEqual(result['complete_case_delta_pt'], 50)
        self.assertEqual(result['full_frozen_conditions_unresolved_delta_bounds_pt'], [25, 75])
        self.assertIsNone(result['complete_case_seed_95pct_pt'])

    def test_missing_or_duplicate_paired_conditions_are_rejected(self):
        with self.assertRaises(AssertionError):
            paired([self.row(1), self.row(2)], [self.row(1)])
        with self.assertRaises(AssertionError):
            paired([self.row(1), self.row(1)], [self.row(1), self.row(1)])
