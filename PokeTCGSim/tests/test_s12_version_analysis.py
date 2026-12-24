"""Paired-version inference must distinguish draws and wrong opponent conditions."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from s12_version_report import summary, paired


def row(seed,winner,version,completed=True):
    return {'side':0,'opponent':'C','opponent_deck':'lucario-v2.1',
            'report':{'seed':seed,'first':0,'decks':[version,'lucario-v2.1'],
                      'winner':winner,'completed':completed}}


class VersionAnalysisTests(unittest.TestCase):
    def test_paired_recipe_change_keeps_draw_score_separate_from_win_rate(self):
        newer=[row(s,0,'water-v1.1') for s in (1,2)]
        older=[row(s,None,'water-v1.0') for s in (1,2)]
        self.assertEqual(paired(newer,older)['delta_pt'],50)
        self.assertEqual(paired(newer,older)['seed_95pct_pt'],[50,50])
        self.assertEqual(paired(newer,older,True)['delta_pt'],100)
        older[0]['opponent_deck']='lucario-v2.2'
        with self.assertRaises(AssertionError):paired(newer,older)

    def test_incomplete_is_unscored_and_does_not_become_draw_or_defeat(self):
        newer=[row(1,None,'water-v1.1',False),row(2,0,'water-v1.1')]
        older=[row(1,0,'water-v1.0'),row(2,None,'water-v1.0')]
        stat=summary(newer)
        self.assertEqual((stat['completed'],stat['wins'],stat['losses'],stat['draws'],stat['incomplete']),(1,1,0,0,1))
        result=paired(newer,older)
        self.assertEqual((result['jointly_completed_pairs'],result['unscored_pairs'],result['delta_pt']),(1,1,50))
