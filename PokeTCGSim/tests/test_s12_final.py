"""Acceptance checks for frozen final allocation and excluded candidate roles."""
from collections import Counter
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'benchmarks'))
from s12_final import aliases, CANDIDATES, PAIRS, BatchConfig


class FinalAllocationTests(unittest.TestCase):
    def test_balanced_physical_and_perspective_ids_are_distinct(self):
        cells = aliases()
        self.assertEqual(set(CANDIDATES), {'A','B','C','F'})
        physical = set(); logical = set(); starts = Counter(); decks = Counter()
        for name, cell in cells.items():
            config = BatchConfig(720, PAIRS, cell['versions'], 1014000)
            for index in range(config.total):
                _, pair, seed, first = config.job(index)
                physical.add((cell['versions'], pair, seed, first))
                for view in cell['views']:
                    role, side = view['candidate'], view['side']
                    key = role, view['opponent'], side, pair, seed, first
                    self.assertNotIn(key, logical)
                    logical.add(key)
                    starts[role, first == side] += 1
                    decks[role, pair[side]] += 1
        self.assertEqual(len(physical),11520)
        self.assertEqual(len(logical),23040)
        self.assertEqual(set(starts.values()),{2880})
        self.assertEqual(set(decks.values()),{1152})

    def test_common_opponent_and_direct_duel_counts(self):
        views = [v for cell in aliases().values() for v in cell['views']]
        self.assertEqual(Counter(v['candidate'] for v in views),Counter({r:8 for r in CANDIDATES}))
        self.assertEqual(sum(v['candidate']=='F' and v['opponent']=='C' for v in views)*720,1440)
