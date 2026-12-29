import csv
from pathlib import Path
import unittest

from .midday_audit import exposure,POLICIES
from .repeat_midday import order


class MiddayTests(unittest.TestCase):
    def test_order_reversal(self):
        cells=[dict(sha=i) for i in range(5)]
        path=list(order(cells))
        self.assertEqual(len(path),20)
        for cell in cells:
            trial=[(b,c) for b,r,c in path if r==cell]
            self.assertEqual([b for b,c in trial],[0,0,1,1])
            self.assertEqual(trial[0][1],trial[3][1])
            self.assertEqual(trial[1][1],trial[2][1])
            self.assertNotEqual(trial[0][1],trial[1][1])
        with self.assertRaises(ValueError):
            list(order(cells[:-1]))

    def test_deadline_transitions(self):
        def series(times):
            return {i:dict(slot=i,finish_s=i/30.+x,changed_a=False,changed_b=False)
                    for i,x in enumerate(times)}
        a=series([.01,.06,.08])
        b=series([.06,.01,.12])
        compared=exposure(a,b)
        self.assertEqual((compared['added50'],compared['saved50']),(1,1))
        self.assertEqual(compared['added100'],1)
        with self.assertRaises(ValueError):
            exposure(a,series([.1]))

    def test_aggregate_consistency(self):
        root=Path(__file__).resolve().parents[1]/'docs/metrics'
        with (root/'midday_repeat.csv').open() as f:
            data={(r['phase'],r['subset']):r for r in csv.DictReader(f)}
        self.assertEqual(len(data),15)
        for (phase,group),r in data.items():
            def n(k):
                return int(r[k])
            self.assertEqual(n('frames'),480*n('recordings'))
            for suffix in ('33','50','100'):
                self.assertEqual(n('two_late'+suffix),n('one_late'+suffix)+n('added'+suffix)-n('saved'+suffix))
            for p in POLICIES:
                self.assertEqual(n(p+'_one'),n(p+'_paired')+n(p+'_lost'))
                self.assertEqual(n(p+'_two'),n(p+'_paired')+n(p+'_gained'))
            if group=='all':
                for k in ('frames','one_late50','two_late50','added50','saved50','stop50_one','stop50_two'):
                    for l,h in [('crossing','others'),('one_first','two_first')]:
                        self.assertEqual(n(k),int(data[phase,l][k])+int(data[phase,h][k]))
