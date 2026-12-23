import unittest

import numpy as np

from .dose_grid import compare
from .gap_evidence import Packet
from .memory_scale import MARGINS, METHODS, RATIO, TRANSFER, START, Monitor, extend, project, ratios
from .test_dose_grid import inputs


class MemoryTests(unittest.TestCase):
    def test_response_curve(self):
        self.assertTrue(np.all(np.diff(RATIO)>0))
        self.assertTrue(np.all(np.diff(TRANSFER)>0))
        self.assertAlmostEqual(RATIO[-1],1.)
        self.assertAlmostEqual(TRANSFER[-1],1.)
        self.assertAlmostEqual(RATIO[40],.635,places=3)
        self.assertEqual(START,69)

    def test_stream_comparison_and_nesting(self):
        t,r,p = inputs(150)
        result = compare(t,r,p)
        z = extend(t,p,result)
        for arm,points in enumerate(p):
            live = Monitor()
            for j,(stamp,ray,point) in enumerate(zip(t,r,points,strict=True)):
                packet = Packet(stamp,stamp+.02,point,j,dict(eye_enu=[0.,0.,0.],ray_enu=ray,track=1),1)
                row = live.push(packet)
                if row is None:
                    continue
                self.assertEqual(row['memory_ratio'] is None,j<START)
                if j>=START:
                    self.assertAlmostEqual(row['memory_ratio'],z[arm,j],places=9)
                for method in METHODS:
                    a = project(packet,row,method)
                    b = result['rules'][method]
                    self.assertAlmostEqual(a['radius_m'],b['radius'][arm,j],places=8)
                    self.assertEqual(a['persistent'],b['active'][arm,j])
                x = [row['factors'][k] for k in ('nominal',*MARGINS,'peak')]
                self.assertEqual(x,sorted(x))
                z2 = [row['factors'][k] for k in ('nominal','screened','strict','peak')]
                self.assertEqual(z2,sorted(z2))

    def test_exact_lag_and_no_future_changes(self):
        t,_,p = inputs()
        expected = ratios(t,p)
        other = p.copy()
        other[:,85:] *= 3.
        actual = ratios(t,other)
        np.testing.assert_array_equal(expected[:,:95],actual[:,:95])
        np.testing.assert_array_equal(ratios(t[:90],p[0:1,:90]),expected[0:1,:90])
        np.testing.assert_array_equal(ratios(t,p*0.),np.ones(expected.shape))

    def test_reset_on_gap_epoch_or_track(self):
        t,r,p = inputs(155)
        for mode in ('gap','epoch','track','invalid'):
            live = Monitor()
            for i,stamp in enumerate(t):
                track = 1+int(i>=80 and mode=='track')
                epoch = 1+int(i>=80 and mode=='epoch')
                stamp += float(i>=80 and mode=='gap')
                obs = dict(track=track,eye_enu=[0.,0.,0.],ray_enu=r[i])
                if i==80 and mode=='invalid':
                    obs = None
                row = live.push(Packet(stamp,stamp+.02,p[0,i],i,obs,epoch))
                if row is not None:
                    reset = 80+int(mode=='invalid')
                    self.assertEqual(row['memory_ratio'] is None,(i if i<80 else i-reset)<START)
