from itertools import product
import unittest

from .projection_true_time_joint import JOINT, STATES, check, classify, read


class WarningTransitions(unittest.TestCase):
    def test_all_patterns(self):
        labels = {(False, False): 'quiet', (False, True): 'gained',
                  (True, False): 'lost', (True, True): 'persistent'}
        for a, b, c, d in product((False, True), repeat=4):
            self.assertEqual(classify(a, b, c, d), (labels[a, c], labels[b, d]))

    def test_net_change_and_individual_outcomes(self):
        cells = check(read(JOINT))
        forward = [cells['along', 25, 'lost', key] for key in STATES]
        self.assertEqual(forward, [68, 5, 10, 158])
        self.assertEqual(sum(forward), 241)
        self.assertEqual(sum(cells['along', 25, x, 'lost'] for x in STATES if x != 'lost'), 15)
        behind = [cells['along', -25, 'gained', key] for key in STATES]
        self.assertEqual(behind, [150, 3, 5, 51])
        self.assertEqual(sum(behind), 209)

    def test_mutations(self):
        rows = read(JOINT)
        with self.assertRaises(ValueError):
            check(rows[:-1])
        with self.assertRaises(ValueError):
            check(rows[1:]+[rows[-1]])
        for name in ('estimated', 'exact'):
            changed = read(JOINT)
            a, b = [r for r in changed if r['axis'] == 'along' and r['shift_m'] == '25'
                    and r[name] == 'lost'][:2]
            a['windows'] = str(int(a['windows'])-1)
            b['windows'] = str(int(b['windows'])+1)
            with self.assertRaises(ValueError):
                check(changed)
