"""Directly enumerate exposure and receipt choices on a small synthetic clock."""
from itertools import combinations, combinations_with_replacement, product
import unittest

from .rooftop_schedule import Packet, inventory, pair, stable_nearest


def oracle(times, interval, frame_error, receipt_error):
    """Scan all integer times, including competitors outside the nominal receipt bounds."""
    winners = set()
    lo, hi = interval
    for stamps in product(*(range(t-frame_error, t+frame_error+1) for t in times)):
        for r, q in product(range(8-receipt_error, 9+receipt_error), range(lo, hi+1)):
            candidates = [(abs(q-t), t, i) for i, t in enumerate(stamps) if 0 <= t <= r]
            winners.add(min(candidates)[2])
    return len(winners) == 1


class NearestTest(unittest.TestCase):
    def test_exact_tie_and_asymmetric_boundaries(self):
        for base in (-10**18, 0, 10**18):
            def stable(lo, hi, err):
                times = [base+t for t in (10, 30, 50)]
                p = Packet('one', base+80, (base+lo, base+hi))
                self.assertEqual(pair(times, base, p, err, 0, True), 'bounded_pair')
                return stable_nearest(times, base, p, err, 0)
            self.assertTrue(stable(20, 20, 0))
            self.assertFalse(stable(20, 21, 0))
            self.assertTrue(stable(22, 39, 1))
            self.assertFalse(stable(21, 39, 1))
            self.assertFalse(stable(22, 40, 1))
            self.assertFalse(stable(30, 30, 10))
            self.assertFalse(stable(30, 30, 11))

    def test_grid(self):
        checked = confirmed = 0
        grid = (-1, 2, 6, 9)
        for n in range(1, len(grid)+1):
            for times, interval, f, r in product(combinations(grid, n),
                    combinations_with_replacement(range(9), 2), (0, 1), (0, 1)):
                p = Packet('one', 8, interval)
                if pair(times, 0, p, f, r, True) != 'bounded_pair':
                    continue
                proof = stable_nearest(times, 0, p, f, r)
                self.assertEqual(proof, oracle(times, interval, f, r), (times, interval, f, r))
                checked += 1
                confirmed += proof
        self.assertEqual((checked, confirmed), (1944, 1222))

    def test_coverage_is_separate(self):
        times = [2_483_333, 2_516_667, 3_500_000]
        for error, stable in ((0, 1), (1, 0)):
            packets = [Packet('one', 2_800_000, (2_500_000-error, 2_500_000+error)),
                       Packet('two', 3_800_000, (3_500_000, 3_500_000))]
            counts = inventory(0, packets, times, 0, 0, True)
            self.assertEqual((counts['windows'], counts['bounded_windows']), (3, 1))
            self.assertEqual(counts['stable_nearest_pairs'], 1+stable)
            self.assertEqual(counts['two_stable_windows'], stable)
            for known, err in ((False, 0), (True, None)):
                missing = inventory(0, packets, times, 0, err, known)
                self.assertEqual(missing['stable_nearest_pairs'], 0)
                self.assertEqual(missing['two_stable_windows'], 0)
