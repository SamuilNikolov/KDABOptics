"""Verify continuous phase boundaries without an optical replay."""
from fractions import Fraction
from pathlib import Path
import unittest

from .projection_frame_phase import cells, HALF_FRAME, RADIUS, published, summary
from .projection_frame_support import read


class PhaseTest(unittest.TestCase):
    def test_cells(self):
        parts = tuple(cells())
        self.assertEqual(len(parts), 25)
        self.assertEqual(sum(r.width for r in parts), 2*HALF_FRAME)
        self.assertEqual(sum(r.width for r in parts if len(r.test_ticks)>1), 480)
        self.assertEqual(sum(r.width == 0 for r in parts), 13)
        self.assertEqual({r.test_ticks for r in parts if r.start == r.end == 0}, {(-1, 0, 1)})
        # Twice the internal resolution, including every boundary and its two sides.
        # An even tick is an isolated point. An odd tick denotes an open interval.
        for j in range(-2*HALF_FRAME, 2*HALF_FRAME+1):
            t = Fraction(j, 2)
            cell, = [r for r in parts if r.start < t < r.end or r.start == t == r.end]
            def intersects(k, radius):
                if k % 2:
                    return (k-1)*250 < t+radius and (k+1)*250 > t-radius
                return abs(k*250-t) <= radius
            ticks = range(-6, 7)
            self.assertEqual([k for k in ticks if intersects(k, 0)], [cell.nominal_tick])
            self.assertEqual(tuple(k for k in ticks if intersects(k, RADIUS)), cell.test_ticks)

    def test_published(self):
        study = published()
        for arm, initial, persistent, lost, peak in (
                (('control', 0), 75350, 75266, 84, 10),
                (('along', -25), 81600, 81321, 279, 36),
                (('along', 25), 90900, 90546, 354, 44),
                (('right', 25), 1034525, 1034414, 111, 15)):
            row = study[arm]
            avg = row['averages']
            self.assertEqual([avg[f]*100 for f in ('nominal', 'persistent', 'lost')],
                             [initial, persistent, lost])
            self.assertEqual(row['ranges']['lost'], (0, peak))
            self.assertEqual(row['pooled_pct'], Fraction(lost, 15840))
        self.assertEqual(study['right', -25], study['right', 25])

    def test_forward_integral(self):
        # The four equal width open intervals between the 1/120 s boundaries
        # have different baselines, even with no perturbation.
        data = published()['along', 25]
        self.assertEqual(data['averages']['nominal'], (939+920+893+884)/4)
        # Only the first and last 1 ms of each open interval can admit a change.
        count = (2+19) + (0+36) + (9+9) + (0+43)
        self.assertEqual(data['averages']['lost'], count*Fraction(3, 100))
        self.assertEqual(data['averages']['new_control'], Fraction(60, 100))
        self.assertEqual(data['averages']['quiet'], Fraction(294, 100))
        self.assertEqual(data['averages']['lost_support'], 0)
        self.assertEqual(data['original']['lost'], 36)
        self.assertEqual(data['original']['nominal'], 920)
        self.assertEqual(data['original']['persistent'], 884)
        rates = [Fraction(x, 1440)*3 for x in (0, 5, 10, 14, 16, 26, 31, 0, 8)]
        self.assertEqual(data['equal_pct'], sum(rates)/9)
        self.assertEqual(data['omit_low_pct'], (sum(rates)-max(rates))/8)
        self.assertEqual(data['omit_high_pct'], (sum(rates)-min(rates))/8)

    def test_damaged_aggregates(self):
        raw = read('projection_frame_phase')
        groups = read('projection_frame_phase_groups')
        earlier = read('projection_retiming'), read('projection_frame_support')
        for bad_rows, bad_groups in ((raw[1:], groups), (raw+[raw[0]], groups),
                                     (raw, groups[1:]), (raw, groups+[groups[0]])):
            with self.assertRaises(ValueError):
                summary(bad_rows, bad_groups, *earlier)
        for field in ('start', 'end', 'nominal_tick', 'first_tick', 'last_tick', 'scheduled',
                      'nominal', 'lost_support', 'new_control', 'quiet', 'persistent', 'lost'):
            with self.assertRaises(ValueError):
                summary([{**raw[0], field: int(raw[0][field])+1}, *raw[1:]], groups, *earlier)
        with self.assertRaises(ValueError):
            summary(raw, [{**groups[0], 'loss_integral': 1800}, *groups[1:]], *earlier)

    def test_manuscript(self):
        root = Path(__file__).resolve().parents[1]/'paper/sections'
        body = (root/'results.tex').read_text(encoding='utf8')
        design = (root/'statistics.tex').read_text(encoding='utf8')
        data = published()['along', 25]
        orig, avg = data['original'], data['averages']
        lo, hi = data['ranges']['lost']
        self.assertIn(r'from $-1/60$ to $1/60$~s', design)
        self.assertIn(r'a further $\pm1$~ms', design)
        self.assertIn(f"{orig['lost']} of {orig['nominal']} new forward warnings "
                      +r"failed to persist over $\pm1$~ms", body)
        self.assertIn(f"losses ranged from {lo} to {hi}. The initial count averaged "
                      f"{avg['nominal']} and the loss averaged {float(avg['lost']):.2f}", body)

    def test_published_tables(self):
        text = (Path(__file__).resolve().parents[1]/'docs/PROJECTION_FRAME_PHASE.md').read_text(encoding='utf8')
        names = {('control', 0): 'Unchanged', ('along', 25): '25 m forward',
                 ('along', -25): '25 m rearward', ('right', 25): '25 m right', ('right', -25): '25 m left'}
        for arm, row in published().items():
            label = names[arm]
            avg, ref = row['averages'], row['original']
            low, high = row['ranges']['lost']
            self.assertIn(f"| {label} | {ref['nominal']:,} | {ref['lost']} | {float(avg['nominal']):,.2f} | "
                          f"{float(avg['persistent']):,.2f} | {float(avg['lost']):.2f} | {low}–{high} |", text)
            if arm[0] == 'right':
                label = '25 m right or left'
            self.assertIn(f"| {label} | {float(row['pooled_pct']):.5f} | {float(row['equal_pct']):.5f} | "
                          f"{float(row['omit_low_pct']):.5f}–{float(row['omit_high_pct']):.5f} |", text)
        open_rows = [v for v in read('projection_frame_phase')
                     if (v['axis'], v['shift_m']) == ('along', '25') and v['start'] != v['end']]
        for i in range(-2, 2):
            left, middle, right = open_rows[3*(i+2):3*(i+3)]
            self.assertEqual(int(middle['lost']), 0)
            label = f'({i}, {i+1})'.replace('-', '−')
            self.assertIn(f"| {label} | {middle['nominal']} | {left['lost']} | {right['lost']} |", text)
