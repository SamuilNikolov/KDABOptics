import unittest
import numpy as np

from .dose_grid import compare, factors, METHODS
from .gap_evidence import Packet
from .rapid_scale import Rapid, RecentScatter


def inputs(n=125):
    rng = np.random.default_rng(87)
    t = np.arange(n)*.2+rng.uniform(-.013,.013,n)
    r = np.stack((np.sin(.07*t),np.cos(.07*t),.01*t),axis=1)
    r /= np.linalg.norm(r,axis=1)[:,None]
    reports = r[None,:,:]*1600.+rng.normal(size=(3,n,3))*np.array([1.,3.,5.])[:,None,None]
    reports[:,30:70,2] += 25.
    return t,r,reports


class GridTests(unittest.TestCase):
    def test_rapid_parity(self):
        t,r,p = inputs()
        result = compare(t,r,p)
        scale = factors(t,p)
        for arm,points in enumerate(p):
            ref = Rapid()
            rough = RecentScatter()
            values = []
            expected = []
            for j,(stamp,ray,q) in enumerate(zip(t,r,points,strict=True)):
                item = Packet(stamp,stamp+.02,q,j,dict(eye_enu=[0.,0.,0.],ray_enu=ray,track=1),1)
                row = ref.push(item)
                f = rough.push(item)
                for k in METHODS:
                    self.assertAlmostEqual(scale[k][arm,j],f[k],places=9)
                self.assertEqual(row is not None,result['valid'][j])
                if row is None:
                    continue
                g = row['geometry']
                self.assertEqual(g['first_s'],t[result['start'][j]])
                values.append([*result['center'][arm,j],*result['velocity'][arm,j],
                               result['scale'][arm,j],result['nearest'][arm,j]])
                expected.append([*g['center_m'],*g['velocity_mps'],g['scale_m'],row['score']*g['scale_m']])
                for k in METHODS:
                    rule = result['rules'][k]
                    self.assertAlmostEqual(rule['radius'][arm,j],4.*g['scale_m']*f[k],places=8)
                    self.assertEqual(rule['active'][arm,j],row['votes'][k]>=2)
            np.testing.assert_allclose(values,expected,atol=1.e-9,rtol=0)

    def test_no_lookahead_or_arm_leakage(self):
        t,r,p = inputs()
        all_outputs = compare(t,r,p)
        for n in (6,16,24,73,100):
            one = compare(t[:n],r[:n],p[1:2,:n])
            for k in METHODS:
                for field in ('active','radius'):
                    np.testing.assert_allclose(one['rules'][k][field][0],
                                               all_outputs['rules'][k][field][1,:n],atol=1.e-9,rtol=0)

    def test_grid_rejects_missing_or_unlinked_geometry(self):
        t,r,p = inputs()
        for args in ((t,r,-p),(t*2,r,p),(t,r*2,p),(t,r,p[0]),(t,r,p*np.nan)):
            with self.assertRaises(ValueError):
                compare(*args)
