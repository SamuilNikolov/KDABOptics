"""Directly enumerate exposure and receipt choices on a small synthetic clock."""
from itertools import combinations, combinations_with_replacement, product
from pathlib import Path
import unittest

from .rooftop_interval import partition
from .rooftop_manifest import represented_epoch
from .rooftop_schedule import Packet, TOLERANCE, inventory, pair, stable_nearest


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
    def test_paper_bounded_age_example(self):
        body = (Path(__file__).resolve().parents[1]/'paper/sections/discussion.tex').read_text(encoding='utf8')
        receipt, error = 3_800_000, 2_000
        evidence = dict(basis='independent_age', record='example', age_us=[292_000, 308_000])
        _, state = represented_epoch(evidence, receipt, error)
        corners = [receipt+j-a for j, a in product((-error, error), evidence['age_us'])]
        self.assertEqual(state, (min(corners), max(corners)))
        self.assertEqual(state, (3_490_000, 3_510_000))
        p = Packet('one', receipt, state)
        for dt, expected in ((0, 'bounded_pair'), (1, 'pair_sensitive'), (1_000, 'pair_sensitive')):
            frame = 3_515_000+dt
            span = max(abs(frame+d-t) for d, t in product((-25_000, 25_000), corners))
            self.assertEqual(span, TOLERANCE+dt)
            self.assertEqual(pair([frame], 2_000_000, p, 25_000, error, True), expected)
        for phrase in (r'3.800\pm0.002', '292 to 308~ms', '[3.490,3.510]', r'3.515\pm0.025',
                       'Moving its midpoint 1~ms later violates the bound', r'$(k-1,k]$~s',
                       'The nearest recorded frame and the nearest track observation '
                       'to the epoch midpoint must both qualify.', 'Ties favor earlier frames.',
                       'Both report conditions use the track observation.',
                       'check the decision itself over the admissible times',
                       r'$k=3,\ldots,14$'):
            self.assertIn(phrase, body)

    def test_two_fixed_pairs_do_not_fix_the_warning(self):
        requests = (2_500_000, 3_500_000, 4_500_000)
        receipts = tuple(t+300_000 for t in requests)
        packets = [Packet(str(i), r, (q-1, q+1))
                   for i, (q, r) in enumerate(zip(requests, receipts))]
        times = (*requests[:2], 4_483_333, 4_516_667)
        ledger = inventory(0, packets, times, 0, 0, True)
        self.assertEqual((ledger['bounded_pair'], ledger['stable_nearest_pairs']), (3, 2))
        self.assertEqual((ledger['windows'], ledger['bounded_windows'], ledger['two_stable_windows']),
                         (3, 1, 1))
        # All vertical residuals are zero. Only the third horizontal residual can change.
        horizontal = (4, 4, 6, 8)
        regions = partition(times, requests, receipts, lock=2_000_000, tolerance=TOLERANCE,
                            start=-1, end=1)
        self.assertEqual({r.slots for r in regions}, {(0, 1, 2), (0, 1, 3)})
        for r in regions:
            total = sum(horizontal[j] for j in r.slots)
            self.assertEqual(total, 14 if r.right4 <= 0 else 16)
            self.assertEqual(abs(total) >= 5*len(r.slots), r.right4 > 0)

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
