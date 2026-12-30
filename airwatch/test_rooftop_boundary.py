"""Hand checks and exhaustive small grids for query and exposure eligibility."""
from collections import Counter
from itertools import combinations, product
import unittest

from .rooftop_interval import partition
from .rooftop_schedule import Packet, TOLERANCE, inventory, pair


def subsets(grid):
    for k in range(len(grid)+1):
        yield from combinations(grid, k)


def reference(times, interval, frame_error, receipt_error, stable):
    """Scan all nominal frames and test each corner of the fixed-pair uncertainty box."""
    low, high = interval
    receipt = 100000
    target = (low+high)/2
    candidates = [(abs(t-target), t) for t in times if 0 <= t <= receipt]
    if (high > receipt+receipt_error or not 0 <= target <= receipt
            or not candidates or min(candidates)[0] > TOLERANCE):
        return False, False
    chosen = min(candidates)[1]
    corners = product((low, high), (chosen-frame_error, chosen+frame_error),
                      (receipt-receipt_error, receipt+receipt_error))
    ok = all(0 <= q <= r and 0 <= t <= r and abs(t-q) <= TOLERANCE for q, t, r in corners)
    return True, stable and ok


class BoundaryTest(unittest.TestCase):
    def test_exact_epochs(self):
        exposures = (-50000, 0, 20000, 60000, 100000, 120000, 160000)
        targets = (-50000, -1, 0, 10000, 40000, 60000, 100000, 100001, 150000)
        reasons = Counter()
        for times in subsets(exposures):
            for q in targets:
                region, = partition(times, [q], [100000], lock=0, tolerance=TOLERANCE, start=0, end=0)
                answer = pair(times, 0, Packet('x', 100000, (q, q)), 0, 0, True)
                self.assertEqual(region.slots[0] >= 0, answer == 'bounded_pair', (times, q))
                reasons[answer] += 1
        self.assertEqual(sum(reasons.values()), 1152)
        self.assertIn('epoch_before_lock', reasons)
        self.assertIn('epoch_after_receipt', reasons)

    def test_fixed_pair(self):
        exposures = (-1, 0, 30000, 100000, 100001)
        intervals = [(-1, -1), (-1, 0), (-1, 1), (0, 0), (0, 1),
                     (14999, 15000), (15000, 15000), (15000, 15001),
                     (20000, 80000), (20000, 80001), (50000, 50000),
                     (90000, 100000), (99999, 100001), (100000, 100000), (100000, 100001)]
        errors = (0, 1, 10000)
        n = 0
        for times, interval, frame, receipt, stable in product(
                subsets(exposures), intervals, errors, errors, (False, True)):
            code = pair(times, 0, Packet('x', 100000, interval), frame, receipt, stable)
            actual = (code in ('bounded_pair', 'receipt_sensitive', 'pair_sensitive'),
                      code == 'bounded_pair')
            self.assertEqual(actual, reference(times, interval, frame, receipt, stable),
                             (times, interval, frame, receipt, stable))
            n += 1
        self.assertEqual(n, 8640)

    def test_one_slot_changes_window(self):
        for origin in (-10**18, 0, 10**18):
            def counts(lo, hi):
                def move(x):
                    return x+origin
                updates = [Packet('x', move(2800000), (move(lo), move(hi))),
                           Packet('y', move(3800000), (move(3500000), move(3500000)))]
                return inventory(origin, updates, list(map(move, (2000000, 2795000, 3500000))),
                                 0, 2000, True)
            for lo, hi, nominal, bounded, reason in (
                    (1999999, 1999999, 0, 0, 'epoch_before_lock'),
                    (1999999, 2000000, 0, 0, 'epoch_before_lock'),
                    (1999999, 2000001, 1, 0, 'pair_sensitive'),
                    (2000000, 2000000, 1, 1, 'bounded_pair'),
                    (2800000, 2800000, 1, 0, 'pair_sensitive'),
                    (2800000, 2800001, 0, 0, 'epoch_after_receipt')):
                result = counts(lo, hi)
                self.assertEqual((result['nominal_windows'], result['bounded_windows']),
                                 (nominal, bounded))
                self.assertEqual(result[reason], 1+bounded)
                self.assertEqual((result['windows'], result['no_update']), (3, 10))
