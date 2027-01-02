"""Check the correction error identities without the private turn histories."""
from collections import Counter
from itertools import product
import unittest

from .projection_omit import TABLE, options, outcomes, read, summarize


class OmissionTests(unittest.TestCase):
    def test_explicit_medians(self):
        for v in product((None, -1000, 0, 400, 450, 500, 550, 1500), repeat=4):
            if v.count(None) > 1:
                with self.assertRaises(ValueError):
                    options(v)
                continue
            key, estimates = options(v)
            expected = []
            for i in range(4):
                x = sorted(t for j, t in enumerate(v) if j != i and t is not None)
                expected.append(x[1] if len(x) == 3 else None)
            self.assertEqual(estimates, expected)
            self.assertEqual(Counter(outcomes(*key)), Counter(None if t is None else t-500 for t in expected))
            k, e, h = key
            if k == 4:
                self.assertEqual(sum(expected), 4*(500+e))
                self.assertEqual(sum(abs(v-500) for v in expected), 4*max(abs(e), h))
                self.assertEqual(sum((v-500)**2 for v in expected), 4*(e*e+h*h))

    def test_missing_and_tied_aircraft(self):
        self.assertEqual(options([450, None, 550, 500]), ((3, 0, 0), [None, 500, None, None]))
        self.assertEqual(options([500, 450, 500, 550]), ((4, 0, 0), [500]*4))
        self.assertEqual(options([400, 450, 500, 550]), ((4, -25, 25), [500, 500, 450, 450]))
        self.assertEqual(options([400, 450, 550, 600]), ((4, 0, 50), [550, 550, 450, 450]))

    def test_bad_values_and_impossible_histogram(self):
        for x in (-1050, 1550, 525, 500.0, False):
            with self.assertRaises(ValueError):
                options([500, x, 500, 500])
        for key in [(3, 0, 50), (4, 0, 25), (2, 0, 0), (4, -1500, 50), (4, 50, -50)]:
            with self.assertRaises(ValueError):
                outcomes(*key)
        rows = read(TABLE)
        for group in (rows[1:], rows+[rows[-1]], [dict(rows[0], corrections=0)]+rows[1:],
                      [dict(rows[0], error_ms=-100)]+rows[1:]):
            with self.assertRaises(ValueError):
                summarize(group)

    def test_public_measures(self):
        r = summarize(read(TABLE))
        self.assertEqual((r['scheduled'], r['missing'], r['changed']), (1920, 72, 1320))
        self.assertEqual((r['already_missing'], r['active_omissions']), (24, 1896))
        self.assertEqual((r['better'], r['worse'], r['straddling_pools']), (538, 778, 62))
        for a, b, n, x, y in (('paired', 'omitted', 1848, 53.03, 62.01),
                              ('active_paired', 'active_omitted', 1824, 52.80, 61.90)):
            self.assertEqual(r[a]['mean_ms'], r[b]['mean_ms'])
            self.assertEqual(r[a]['n'], n)
            self.assertEqual(r[b]['n'], n)
            self.assertEqual((round(r[a]['mae_ms'], 2), round(r[b]['mae_ms'], 2)), (x, y))
        gaps = r['half_gap_counts']
        self.assertEqual(sum(gaps.values()), 456)
        self.assertEqual(sum(n for h, n in gaps.items() if h >= 100), 33)
        self.assertEqual(sum(n for h, n in gaps.items() if h > 0)*4, r['changed'])


if __name__ == '__main__':
    unittest.main()
