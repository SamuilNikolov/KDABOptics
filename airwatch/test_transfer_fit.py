import unittest
import numpy as np

from .gear_trials import camera
from .joint_pair import choose, opening, lock
from .stereo_opening_motion import motion
from .stereo_confirmation import resolve
from .test_pixel_pair import FakeLens, detection
from .wheel_bundle import fit
from .wheel_bundle_trials import experiment


class WheelSequence(unittest.TestCase):
    def setUp(self):
        self.t=np.arange(-10.,11.)
        self.x=1680.-70.*self.t
        self.f=27000.*(1.+self.t*.003)
        self.u=camera(self.x,235.,0.,np.deg2rad(.6),self.f)+np.sin(self.t)*200.+900.

    def test_projection_and_translation(self):
        for mode,focal in [('logged',self.f),('drift',27000.),('self',26500.),('free',26000.)]:
            result=fit(self.t,self.u,235.,focal,mode)
            np.testing.assert_allclose(result.range_at(self.t),self.x,atol=.001)
            self.assertAlmostEqual(result.aspect_deg,.6,places=4)
            self.assertAlmostEqual(result.speed_mps,70.,places=4)
            self.assertLess(result.rms_px,1.e-5)
            self.assertFalse(result.boundary)

    def test_invalid(self):
        for t,u,f,mode in [(self.t,self.u,27000.,'logged'),
                            (self.t,self.u[[1,0,2]],27000.,'yaw'),
                            (self.t[::-1],self.u,27000.,'locked'),
                            (self.t,self.u,-1.,'free')]:
            with self.assertRaises(ValueError):
                fit(t,u,235.,f,mode)

    def test_matched(self):
        rows=list(experiment(n=2))
        self.assertEqual(len(rows),30)
        self.assertTrue(all(r['solved']==2 for r in rows))


class OpeningTests(unittest.TestCase):
    def test_confirmation_never_promotes(self):
        for rule in ('visual','conflict','require','stable'):
            self.assertIsNone(resolve(None,['DA42']*3,rule))
            self.assertEqual(resolve('B739',['DA42']*3,rule),'B739')
        self.assertEqual(resolve('DA42',[None]*3,'conflict'),'DA42')
        self.assertIsNone(resolve('DA42',['DA62']*3,'conflict'))
        self.assertIsNone(resolve('DA42',['DA42',None,'DA42'],'stable'))
        self.assertIsNone(resolve('DA42',[None]*3,'require'))
        self.assertEqual(resolve('DA62',['DA62']*3,'stable'),'DA62')

    def test_gate(self):
        self.assertIsNone(choose({(3,1):29}))
        self.assertIsNone(choose({(3,1):30,(3,2):21}))
        self.assertEqual(choose({(3,1):30,(3,2):20}),(3,1))

    def test_no_lookahead(self):
        def make(slot,key):
            return dict(slot=slot,detections=[dict(detection([100.,0.,0.]),track=key)])
        a=FakeLens([0,0,0]),[],dict(samples=[make(i,1) for i in range(150)])
        b=FakeLens([0,10,0]),[],dict(samples=[make(i,2 if i<66 else 3) for i in range(150)])
        decision=opening(a,b)
        self.assertEqual(decision,(1,2))
        first,linked=lock(a,b,decision)
        self.assertEqual(len(first[1]),90)
        self.assertEqual(len(linked[1]),6)
        self.assertEqual(linked[1][0][0],2.)
        self.assertFalse(lock(a,b,None)[1][1])

    def test_motion_does_not_use_opening_slots(self):
        left=FakeLens([0,0,0])
        right=FakeLens([0,250,0])
        rows=[(i/30.,detection([1000.+i,0.,0.])) for i in range(60,480)]
        p,v,ok,spans=motion((left,rows,{}),(right,rows,{}))
        self.assertEqual(int(ok.sum()),116)
        self.assertFalse(ok[:15].any())
        self.assertTrue(ok[15:].all())
        self.assertFalse(spans[15,31:].any())
        np.testing.assert_allclose(p[15],[1090.,0.,0.],atol=1.e-6)
        np.testing.assert_allclose(v[15],[30.,0.,0.],atol=1.e-6)
