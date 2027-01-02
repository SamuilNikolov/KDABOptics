"""Cross-check ideal phase lengths against the field code on constructed clocks."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
from io import StringIO
from itertools import product
from pathlib import Path
import unittest

from .rooftop_manifest import represented_epoch
from .rooftop_phase import Design, EXAMPLES, main, row
from .rooftop_schedule import Packet, SECOND, TOLERANCE, nearest_index
from .rooftop_track import assignments


def train(epoch):
    # For 10 ms this duplicates the 292-308 ms age bounds in the paper.
    receipt = 2_800_000
    items = []
    for i in range(12):
        t = receipt+i*SECOND
        evidence = dict(basis='independent_age', record='constructed',
                        age_us=[302_000-epoch, 298_000+epoch])
        _, interval = represented_epoch(evidence, t, 2_000)
        items.append(Packet(str(i), t, interval))
    return items


def frames(period3, phase3):
    """Integer microseconds rounded from the test grid of three ticks per us."""
    # The first nominal epoch is at 2.5 s. Include all exposures in [0,15 s).
    start = (7_500_000 + phase3) % period3
    return [(t+1)//3 for t in range(start, 45*SECOND, period3) if (t+1)//3 < 15*SECOND]


def audit(packets, times, indices=None):
    if indices is None:
        indices = list(range(len(times)))
    return assignments(0, packets, times, 25_000, (True, 2_000, []), indices, True)


class PhaseLengths(unittest.TestCase):
    def test_paper_example_and_independent_comparison(self):
        d = Design(30, 25_000, 10_000)
        self.assertEqual(d.margin, 15_000)
        self.assertEqual(train(d.epoch_us)[1].state, (3_490_000, 3_510_000))
        pair, window, none, all_three, independent, independent_all = d.summary()
        self.assertEqual((pair, window, none, all_three),
                         (Fraction(9, 10), Fraction(9, 10), Fraction(1, 10), Fraction(9, 10)))
        # Count independent acceptances by enumerating the four report outcomes.
        for design in EXAMPLES:
            p, _, _, _, q, full = design.summary()
            brute = sum(p**sum(b)*(1-p)**(4-sum(b))
                        for b in product((0, 1), repeat=4) if sum(b) >= 2)
            self.assertEqual((q, full), (brute, brute**3))
        self.assertEqual((independent, independent_all), (Fraction(9963, 10000), independent**3))

    def test_regular_fractional_rate(self):
        d = Design(Fraction(30_000, 1001), 25_000, 10_000)
        self.assertEqual(30*d.period-SECOND, 1000)
        self.assertEqual(d.phase_fractions(), (0, 0, Fraction(213, 1001), Fraction(788, 1001)))
        self.assertEqual(d.summary()[:2], (Fraction(900, 1001), Fraction(930, 1001)))

    def test_every_example_at_all_grid_cells(self):
        # The grid in each case contains every threshold crossing. Check a point
        # inside every cell with the actual recording and frozen track inventories.
        checked = 0
        for d, steps in zip(EXAMPLES, (25, 8, 1001, 20, 1, 1, 10, 10), strict=True):
            packets = train(d.epoch_us)
            length3 = 3*d.period
            self.assertEqual(length3 % (2*steps), 0)
            for a, b, _ in d.cells():
                self.assertEqual((a*steps/d.period) % 1, 0)
                self.assertEqual((b*steps/d.period) % 1, 0)
            counts = Counter()
            for i in range(steps):
                phase3 = int(length3)*(2*i+1)//(2*steps)
                times = frames(int(length3), phase3)
                found, assigned = audit(packets, times)
                mask = sum(w[0] << (4*j) for j, w in enumerate(assigned))
                self.assertEqual(d.mask(Fraction(phase3, 3)), mask)
                self.assertEqual(found['recorded_pairs'], mask.bit_count())
                self.assertEqual(found['eligible_pairs'], mask.bit_count())
                self.assertEqual(found['changed_frame_pairs'], 0)
                self.assertEqual(found['stable_track_pairs'], 0)
                counts[found['eligible_windows']] += 1
                checked += 1
            self.assertEqual(tuple(Fraction(counts[i], steps) for i in range(4)), d.phase_fractions())
        self.assertEqual(checked, 1076)

    def test_exact_endpoint_and_guarantee(self):
        self.assertEqual(TOLERANCE, 50_000)
        yes = (1 << 12)-1
        d = Design(30, 25_000, 10_000)
        for side in (-1, 1):
            self.assertEqual(d.mask(side*15000), yes)
            self.assertEqual(d.mask(side*15001), 0)
            for u, count in [(15_000, 12), (15_001, 0)]:
                ledger, _ = audit(train(10_000), frames(100_000, 3*side*u))
                self.assertEqual(ledger['eligible_pairs'], count)
        self.assertFalse(d.guaranteed)
        for fps, boundary in [(30, 8333), (60, 16666)]:
            self.assertTrue(Design(fps, 25_000, boundary).guaranteed)
            self.assertFalse(Design(fps, 25_000, boundary+1).guaranteed)
        tie = Design(50, 25_000, 15_000)
        self.assertTrue(tie.guaranteed)
        self.assertEqual(tie.mask(10_000), yes)
        times = frames(60_000, 30_000)
        ledger, windows = audit(train(15_000), times)
        self.assertEqual(ledger['eligible_pairs'], 12)
        self.assertEqual(times[windows[0][1][0]], 2_490_000)
        self.assertEqual(nearest_index([0, 2], 0, 2, 2), 0)

    def test_zero_allowance_for_phase_and_impossible_case(self):
        d = Design(30, 25_000, 25_000)
        self.assertEqual(d.summary(), (0, 0, 1, 0, 0, 0))
        self.assertEqual(d.mask(0), 4095)
        self.assertEqual(d.mask(1), 0)
        self.assertEqual(Design(60, 25_000, 25_001).mask(0), 0)

    def test_missing_observations_do_not_inherit_the_guarantee(self):
        d = Design(60, 25_000, 10_000)
        self.assertTrue(d.guaranteed)
        times = frames(50_000, 0)
        packets = train(10_000)
        # One missing tracked observation at each of the first three epochs.
        omit = {times.index(t) for t in (2_500_000, 3_500_000, 4_500_000)}
        kept = [i for i in range(len(times)) if i not in omit]
        ledger, windows = audit(packets, times, kept)
        self.assertEqual((ledger['recorded_pairs'], ledger['eligible_pairs']), (12, 9))
        self.assertEqual((windows[0][0], ledger['eligible_windows']), (8, 2))
        # The same missing frames in the recording now affect both inventories.
        ledger, _ = audit(packets, [times[i] for i in kept])
        self.assertEqual((ledger['recorded_pairs'], ledger['eligible_pairs']), (9, 9))

    def test_boundaries_excluded_from_periodic_argument(self):
        times = frames(50_000, 0)
        for packet in (Packet('start', 2_300_000, (1_990_000, 2_010_000)),
                       Packet('end', 2_510_000, (2_490_000, 2_510_000)),
                       Packet('unstable', 3_000_000, (2_490_000, 2_510_000))):
            self.assertEqual(audit([packet], times)[0]['eligible_pairs'], 0)
        for invalid in [(0, 0, 0), (False, 0, 0), (30., 0, 0), (1, -1, 0), (1, 0, False)]:
            with self.assertRaises(ValueError):
                Design(*invalid)
        with self.assertRaises(ValueError):
            EXAMPLES[0].mask(0.)

    def test_cli(self):
        output = StringIO()
        with redirect_stdout(output):
            main(['--fps', '30000/1001', '--camera-us', '25000', '--epoch-us', '10000'])
        self.assertIn(row(EXAMPLES[2]), output.getvalue())
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            main(['--fps', '30'])
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            main(['--fps', '1/0', '--camera-us', '0', '--epoch-us', '0'])

    def test_published_table(self):
        body = (Path(__file__).resolve().parents[1]/'docs/ROOFTOP_PHASE.md').read_text(encoding='utf8')
        lines = [s for s in body.splitlines() if s.startswith('| ') and not s.startswith('| fps')]
        self.assertEqual(lines, [row(d) for d in EXAMPLES])
        self.assertIn('1,076', body)
        self.assertIn('788/1001', body)

    def test_paper_phase_is_shared_across_reports(self):
        body = (Path(__file__).resolve().parents[1]/'paper/sections/discussion.tex').read_text(
            encoding='utf8')
        # Infer the position allowance from the same age and receipt example.
        l, h = train(10_000)[1].state
        self.assertEqual((l, h), (3_490_000, 3_510_000))
        d = Design(30, 25_000, (h-l)//2)
        p, _, zero, all_three, _, independent = d.summary()
        self.assertEqual((p, zero), (all_three, 1-all_three))
        self.assertNotEqual(all_three, independent)
        self.assertTrue(Design(60, d.camera_us, d.epoch_us).guaranteed)
        self.assertIn(f"These half widths allow {d.margin//1000}~ms between midpoints. "
                      f"With a complete track at exactly {d.fps} frames/s, periodic 1~Hz epochs "
                      "repeat the same phase. All twelve pairs meet the separation limit for "
                      rf"$2({d.margin/SECOND:.3f})({d.fps})={100*float(p):.0f}\%$ of initial phases "
                      "and all fail for the rest. At 60 frames/s every phase meets this limit.", body)
        self.assertIn("Timing uncertainty must preserve the chosen update.", body)


if __name__ == '__main__':
    unittest.main()
