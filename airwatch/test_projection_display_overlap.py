"""One optical exposure can recur under several simulated reporting histories."""
import csv
from pathlib import Path
import unittest

from .projection_display_overlap import joint, summary


class Overlap(unittest.TestCase):
    def test_strict_sign_and_inclusive_magnitude(self):
        self.assertEqual(joint(3, 2, -25., -1., 9., 7., 25), (True, True, True, True, False))
        self.assertEqual(joint(5, 1, 24.9, 0., 25., -8., -25), (False, False, False, False, True))
        self.assertIsNone(joint(1, 0, *([float('nan')]*4), 25))
        with self.assertRaises(ValueError):
            joint(3, 1, 25., float('nan'), 1., 1., -25)

    def test_aggregate_overlap(self):
        def read(name):
            path = Path(__file__).resolve().parents[1]/'docs/metrics'/('projection_'+name+'.csv')
            with path.open(encoding='utf8') as f:
                return list(csv.DictReader(f))

        data = read('display_overlap')
        rows = {(r['profile'], r['clock'], r['axis'], r['shift_m'], r['subset']): r
                for r in read('display_reference')}
        signs = {(r['profile'], r['clock'], r['shift_m']): r for r in read('bearing_signs')}
        self.assertEqual(len(data), 16)
        self.assertEqual({(r['profile'], r['clock'], r['shift_m']) for r in data}, set(signs))
        for r in data:
            key = r['profile'], r['clock']
            base = rows[key+('control', '0', 'all')]
            large = rows[key+('control', '0', 'large_warned')]
            changed = rows[key+('right', r['shift_m'], 'all')]
            self.assertEqual(r['large_warned'], large['paired'])
            self.assertEqual(r['paired'], base['paired'])
            self.assertEqual(r['paired'], changed['paired'])
            self.assertEqual(r['large_removed'], base['large_removed'])
            self.assertEqual(int(r['large']), int(base['large_removed'])+int(base['large_retained']))
            self.assertEqual(r['wrong'], signs[key+(r['shift_m'],)]['wrong_sign'])
            self.assertEqual(r['wrong'], changed['wrong_measured'])
            self.assertEqual(r['wrong_corrected'], r['wrong'])
            self.assertEqual(changed['wrong_reference'], '0')
            self.assertLessEqual(int(r['both']), min(int(r['wrong']), int(r['large'])))
            self.assertLessEqual(int(r['large_distinct_exposures']), int(r['large_exposure_uses']))
            self.assertLessEqual(int(r['large_histories']), 96*int(r['large_recordings']))
            self.assertLessEqual(int(r['large_blocks']), 3*int(r['large_recordings']))

    def test_reuse(self):
        flags = joint(3, 2, 25., 4., 7., -18., -25)
        data = [(2, 1, 0, 0, (13, 30), flags), (2, 1, 1, 0, (14, 30), flags),
                (2, 1, 1, 1, (46, 60), flags), (3, 1, 1, 0, (13, 30), flags)]
        r = summary('guarded', 'shared', -25, data)
        self.assertEqual([r[k] for k in ('large', 'wrong', 'both', 'large_histories', 'large_blocks',
                                        'large_exposure_uses', 'large_distinct_exposures')], [4, 4, 4, 3, 3, 8, 7])
        with self.assertRaises(ValueError):
            summary('guarded', 'shared', -25, [(2, 1, 0, 0, (13, 13), flags)])
