"""Check the sensitivity calculation using only aggregate results and small exact examples."""
from collections import defaultdict
from itertools import product
import unittest

from .projection_timing_selection import ROOT, TABLE, change, check_selection, decompose, raw_bounds, read, recover


class TimingSelection(unittest.TestCase):
    def test_control_selection_in_repeats(self):
        data = check_selection(read(TABLE))
        self.assertEqual(len(data), 64)
        for s in ('quiet','new','raw','quiet_minus_new','raw_minus_new'):
            self.assertGreater(data['along',s,'pooled_pp']['low'], 0)
        self.assertEqual(data['right','raw','pooled_pp']['tied'], 64)
        self.assertEqual(data['right','new','pooled_pp']['tied'], 7)
        self.assertEqual(data['along','raw','difference']['original'], 233)

    def test_changes_to_direct_replay(self):
        for scope, name, field, value in [('raw','estimated_before','original','1535'),
                                          ('new','estimated_change','original','-221'),
                                          ('quiet','estimated_before','original','916'),
                                          ('quiet_minus_new','pooled_pp','average','0.25')]:
            rows = read(TABLE)
            row, = [r for r in rows if (r['axis'],r['scope'],r['measure']) == ('along',scope,name)]
            row[field] = value
            with self.subTest(scope=scope, name=name), self.assertRaises(ValueError):
                check_selection(rows)

    def test_all_allocations(self):
        # Each of four windows can be matched or omitted and can have either decision in each arm.
        possible = defaultdict(set)
        for assignments in product(product((0, 1), repeat=3), repeat=4):
            keep, ctrl, warn = zip(*assignments)
            new = [w and not c for c,w in zip(ctrl,warn)]
            def retained(values):
                return sum(v for v,k in zip(values,keep) if k)
            key = (4, sum(ctrl), sum(new), sum(keep), retained(ctrl), retained(new), sum(warn))
            possible[key].add(retained(warn))
        for key, counts in possible.items():
            self.assertEqual(raw_bounds(*key), (min(counts), max(counts)))

    def test_invalid_partitions(self):
        with self.assertRaises(ValueError):
            raw_bounds(8, 3, 5, 6, 2, 5, 6)
        with self.assertRaises(ValueError):
            raw_bounds(8, 3, 5, 6, 2, 4, 4)
        with self.assertRaises(ValueError):
            decompose(4, 0, [0]*4, [0]*4)
        with self.assertRaises(ValueError):
            decompose(5, 4, [2]*4, [0]*4)

    def test_partition_and_bounds(self):
        data = recover()
        for row in data.values():
            self.assertEqual(row['quiet_pp']+row['denominator_pp']+row['additional_pp'], row['matched_pp'])
        forward = data['along', 25]
        self.assertEqual(forward['raw_contrast'], (110,321))
        self.assertEqual(data['along', -25]['raw_contrast'], (-295,-105))
        self.assertEqual(data['right', 25]['raw_contrast'], (0,0))
        self.assertEqual(change(data['right', 25]['all_new']), 21)
        self.assertEqual(change(forward['omitted_new']), -15)
        self.assertEqual(change(forward['all_new']), 217)

    def test_public_tables(self):
        doc = (ROOT.parent/'PROJECTION_TIMING_SELECTION.md').read_text(encoding='utf8')
        data = check_selection(read(TABLE))
        for label, scope in [('All warnings, matched reports','raw'), ('New warnings, matched reports','new'),
                             ('Four quiet controls','quiet'), ('Effect of requiring four quiet controls','quiet_minus_new')]:
            series = data['along',scope,'pooled_pp']
            cells = [f'{series[f]:.2f}' for f in ('original','average','sd','low','high')]
            self.assertIn('| '+' | '.join([label,*cells])+' |', doc)
        for scope in ('raw','quiet'):
            sizes = data['along',scope,'matched']
            self.assertIn(f"{sizes['low']:,.0f} and {sizes['high']:,.0f}" if scope == 'raw'
                          else f"{sizes['low']:,.0f} to {sizes['high']:,.0f}", doc)
        row = recover()['along', 25]
        n, q = row['matched'], row['quiet']
        for field,size in [('quiet_new', q), ('omitted_new', n-q), ('all_new', n)]:
            seq = row[field]
            cells = [f'{v:,}'.replace('-', '−') for v in (size, *seq, change(seq))]
            self.assertIn('| '+' | '.join(cells)+' |', doc)
        for i, (lo,hi) in enumerate(row['bounds']):
            method = ('Estimated', 'Exact')[i//2]
            age = ('Nominal', 'Extra 100 ms')[i%2]
            self.assertIn(f'| {method} | {age} | {lo:,} | {hi:,} |', doc)
        for name in ('denominator_pp', 'additional_pp'):
            self.assertIn(f"{-float(row[name]):.3f}", doc)
        self.assertIn(f"{float(row['matched_pp']):.2f} points on all {n:,}", doc)
