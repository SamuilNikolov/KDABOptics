import json
import unittest

import numpy as np

from .sight_envelope import Allowance,Monitor,RULES,limits,triples


class SightEnvelopeTests(unittest.TestCase):
    def test_receiver_does_not_depend_on_association(self):
        from .test_receiver import values,inputs
        from .receiver import Receiver
        events = inputs()
        ref = list(Receiver('A').run(events))
        output = list(Receiver('A',envelope='clock').run(events))
        reports = values(output,'reports')
        seen = 0
        for r in reports:
            x = r.pop('envelope')
            if r['link_sequence'] is None and x['status']!='unavailable':
                seen += 1
        self.assertGreater(seen,0)
        self.assertEqual(ref,output)

    def test_bounded_errors_with_distractors(self):
        rng = np.random.default_rng(748)
        def unit(v):
            return v/np.linalg.norm(v,axis=-1,keepdims=True)
        t = 700
        axis = unit(rng.normal(size=(t,3)))
        side = unit(np.cross(axis,rng.normal(size=(t,3))))
        error = np.radians(rng.uniform(-.12,.12,t))
        sight = axis*np.cos(error[:,None])+side*np.sin(error[:,None])
        rays = np.stack([sight,unit(rng.normal(size=(t,3)))],axis=1)
        valid = np.ones((t,2),bool)
        dt = rng.uniform(0.,.064,t)
        delta = rng.normal(size=(4,t,3))*150.
        target = np.linalg.norm(np.cross(delta,axis),axis=-1)
        for k,b in RULES.items():
            displacement = b.speed_mps*(dt+b.clock_s)
            measured = (axis*rng.uniform(700.,2500.,(t,1))+delta+
                        unit(rng.normal(size=(t,3)))*displacement[:,None]+
                        unit(rng.normal(size=(t,3)))*b.position_m)
            low,high = limits(measured,rays,valid,dt)[k]
            self.assertTrue(np.all((low<=target+1.e-8)&(target<=high+1.e-8)))
            one = limits(measured,rays[:,:1],valid[:,:1],dt)[k]
            self.assertTrue(np.all((low<=one[0]+1.e-8)&(high>=one[1]-1.e-8)))

    def test_analytic_axes_and_missing(self):
        p = np.array([[[0.,300.,0.],[0.,300.,0.],[0.,-300.,0.],[1.,2.,3.]]])
        u = np.array([[[0.,1.,0.]],[[1.,0.,0.]],[[0.,1.,0.]],[[0.,0.,0.]]])
        valid = np.array([[True],[True],[True],[False]])
        lo,hi = limits(p,u,valid,np.zeros(4),dict(test=Allowance(0.,0.,0.)))['test']
        np.testing.assert_allclose(lo[0,:3],[0.,300.,0.])
        np.testing.assert_allclose(hi[0,:3],[0.,300.,0.])
        self.assertTrue(np.isnan(lo[0,-1]) and np.isnan(hi[0,-1]))
        with self.assertRaises(ValueError):
            limits(p,u,~valid,np.zeros(4))
        with self.assertRaises(ValueError):
            Allowance(1.,-.2)

    def test_no_interpolation_across_camera_or_report_loss(self):
        m = Monitor('wide')
        t = np.array([0.,.2,.4,.6,.8,1.,1.2,1.6,1.8,2.,2.2,2.4,2.6])
        p = np.tile([100.,1200.,0.],(len(t),1))
        valid = np.ones((len(t),1),bool)
        valid[3] = False
        ray = np.tile([0.,1.,0.],(len(t),1,1))
        lo,hi = limits(p[None],ray,valid,np.full(len(t),.02))['wide']
        expected = triples(t,lo[0]>0.)
        for i,s in enumerate(t):
            obs = [dict(eye_enu=[0.,0.,float(i>=10)],ray_enu=ray[i,0])] if valid[i,0] else []
            out = m.push(s,s+.02,p[i],obs)
            json.dumps(out,allow_nan=False)
            if i<10:
                self.assertEqual(out['positive_triple'],expected[i])
                if obs:
                    np.testing.assert_allclose(out['transverse_m'],[lo[0,i],hi[0,i]])
            else:
                self.assertEqual(out['positive_triple'],i==12)
        self.assertEqual(m.push(2.8,2.9,p[0],obs)['status'],'unavailable')
        with self.assertRaises(ValueError):
            m.push(2.7,2.8,p[0],obs)
