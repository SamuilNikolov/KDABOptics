"""All-finish availability is counted on complete trailing windows only."""
import unittest
from .finish_continuity import COATS,continuity


def trial(n):
    return {c:['DA42']*n for c in COATS},{c:[True]*n for c in COATS}


class ContinuityTests(unittest.TestCase):
    def test_contiguous(self):
        row = continuity(*trial(31),'DA42')
        self.assertEqual((row['first_5_ms'],row['first_30_ms']),(133.333,966.667))
        self.assertEqual((row['complete_5'],row['complete_30']),(27,2))
        self.assertEqual((row['longest_correct'],row['longest_internal_gap']),(31,0))

    def test_endpoint_exclusions(self):
        labels,seen = trial(40)
        for i in (0,1,7,8,9,39):
            labels['blue'][i] = ''
        row = continuity(labels,seen,'DA42')
        self.assertEqual((row['longest_correct'],row['longest_internal_gap'],row['internal_gaps']),(29,3,1))
        self.assertEqual((row['first_5_ms'],row['complete_5']),(200.,26))
        self.assertIsNone(row['first_30_ms'])
        self.assertEqual((row['controls_correct'],row['abstention_only']),(40,6))

    def test_precedence(self):
        labels,seen = trial(3)
        labels['white'] = ['','','']
        seen['white'] = [False,False,True]
        labels['red'][1] = 'DA62'
        row = continuity(labels,seen,'DA42')
        self.assertEqual((row['any_wrong'],row['any_missed_without_wrong'],row['abstention_only']),(1,1,1))
        self.assertEqual((row['all_correct'],row['longest_correct'],row['internal_gaps']),(0,0,0))
        self.assertIsNone(row['first_5_ms'])

    def test_invalid(self):
        labels,seen = trial(10)
        seen['repeat'][3] = False
        with self.assertRaises(ValueError):
            continuity(labels,seen,'DA42')
        seen['repeat'].pop()
        with self.assertRaises(ValueError):
            continuity(labels,seen,'DA42')
        del labels['repeat']
        with self.assertRaises(ValueError):
            continuity(labels,seen,'DA42')
