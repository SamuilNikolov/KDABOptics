import csv
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from .forward_run import BLOCK,SHAPE,SIZES,load_one,schedule
from .velocity_fit import fit,integral,METHODS


def fixture(sign=1,bias=2.,size=25.):
    fixes,views = [],[]
    for i in range(12):
        t = float(i)
        x = 45.*t-250.
        fixes.append([t,[x+(i>=6)*sign*size,800.,0.],[45.+bias,0.,0.]])
        length = np.hypot(x,800.)
        views.append([t,[800./length,-x/length,0.],800./length])
    return dict(before=6),dict(n=12,estimate_m=sign*size-bias*6.),dict(
        fixes=fixes,views=views,eye=[0.,0.,0.])


class SpeedFitTests(unittest.TestCase):
    def test_irregular_integral(self):
        t = np.array([0.,1.,1.5,3.8,5.])
        np.testing.assert_allclose(integral(t)@(35.+.6*t),35.*t+.3*t**2)

    def test_noiseless_bias_and_sign(self):
        for sign in (-1,1):
            for bias in (-2.,0.,2.):
                values,info = fit(*fixture(sign,bias))
                self.assertEqual(set(values),set(METHODS))
                self.assertAlmostEqual(info['optical'],bias,delta=.15)
                self.assertAlmostEqual(values['combined'],25.*sign,delta=1.)
                self.assertAlmostEqual(values['optical'],25.*sign,delta=1.)

    def test_no_post_positions_enter_camera_speed(self):
        first,update,audit = fixture()
        before = fit(first,update,audit)[1]['optical']
        for fix in audit['fixes'][6:]:
            fix[1][0] -= 80.
        self.assertEqual(fit(first,update,audit)[1]['optical'],before)

    def test_future_samples_do_not_leak(self):
        first,update,audit = fixture()
        update['n'] = 9
        before = fit(first,update,audit)
        audit['views'][9:] = [None]*3
        audit['fixes'][9:] = [None]*3
        self.assertEqual(fit(first,update,audit),before)
        audit['views'] = [None]*12
        self.assertEqual(fit(first,update,audit)[1]['information'],0.)
        with self.assertRaises(ValueError):
            fit(first,dict(update,n=8),audit)

    def test_block_includes_all_offsets(self):
        combinations = set()
        for i in range(BLOCK):
            seed,size = schedule(i)
            combinations.add(((seed//3)%3,size))
        self.assertEqual(combinations,{(a,s) for a in range(3) for s in SIZES})
        self.assertEqual(len({schedule(i)[0] for i in range(500)}),500)

    def test_invalid_checkpoint(self):
        with TemporaryDirectory() as d:
            f = Path(d)/'test.gz'
            f.write_bytes(gzip.compress(bytes(40+4*np.prod(SHAPE))))
            with self.assertRaises(ValueError):
                load_one(f,0)

    def test_counts_on_published_support(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics/velocity'
        for role,sizes,n in [('test',1,1080),('fixed',3,360)]:
            with (root/(role+'.csv')).open() as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows),8*sizes*len(METHODS)*3)
            supports = {}
            for r in rows:
                self.assertEqual(int(r['n']),n)
                self.assertEqual(int(r['controls']),n//2)
                self.assertEqual(int(r['ahead'])+int(r['behind']),int(r['accurate']))
                self.assertLessEqual(int(r['accurate']),int(r['eligible']))
                key = r['case'],r['size']
                entry = (r['false'],r['eligible'])
                self.assertEqual(supports.setdefault(key,entry),entry)
