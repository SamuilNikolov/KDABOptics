import unittest

import numpy as np

from .chord_trial import CASES,INTERVALS,METHODS,POSITIONS,decisions,score,validate


def trial():
    t = np.arange(21)*.2
    f = [dict(t=s,status='estimated',available_s=s+.5,track=1,ray_enu=[0.,1.,0.],
              eye_enu=[0.,0.,0.],rate_rad_s=[0.,0.],span_m=1000.) for s in t]
    p = np.tile([0.,1000.,0.],(len(t),1))
    v = np.tile([4.,20.,3.],(len(t),1))
    return t,f,p,v


class TrialTests(unittest.TestCase):
    def test_velocity_and_interior_missing_span(self):
        t,f,p,v = trial()
        f[8]['span_m'] = None
        result = decisions(t,f,p,v)
        for n in INTERVALS:
            self.assertEqual(set(result[n]),set(METHODS)-({'rate_span'} if n==20 else set()))
            for x in result[n].values():
                np.testing.assert_allclose(x,[4.,3.])
        f[8] = dict(status='no_link')
        self.assertEqual(set(decisions(t,f,p,v)),{5,10})

    def test_downstream_attribution_and_scale(self):
        t,f,p,v = trial()
        audit = ['verified']*len(t)
        audit[8] = 'wrong'
        audit[12] = 'unknown'
        values = decisions(t,f,p,v)
        rows = list(score(t,p/1000.,v,values,audit))
        for r in rows:
            self.assertEqual(r['status'],{20:'wrong',10:'unknown',5:'verified'}[r['intervals']])
            np.testing.assert_allclose(r['value'],r['expected'])
        full = [dict(r,position=pos,case=c,expected=[0.,0.] if c=='nominal' else r['expected'])
                for pos in POSITIONS for c in CASES for r in rows]
        validate(None,full)
        with self.assertRaises(ValueError):
            validate(None,full[:-1])
        full[0]['value'] = [0.,0.]
        with self.assertRaises(ValueError):
            validate(None,full)

    def test_rotating_ray_vector_transport(self):
        t,f,p,v = trial()
        for i,a in enumerate(np.linspace(-.4,.4,len(t))):
            r = np.array([np.sin(a),np.cos(a),0.])
            p[i] = 1000.*r
            f[i].update(ray_enu=r.tolist(),rate_rad_s=[.2,0.])
            v[i] = [200.*np.cos(a),-200.*np.sin(a),3.]
        x = decisions(t,f,p,v)[20]
        np.testing.assert_allclose(x['rate_ray'],[0.,3.],atol=1.e-8)
        # Sampled velocities give a small trapezoidal integration error.
        np.testing.assert_allclose(x['ray'],[0.,3.],atol=.03)
