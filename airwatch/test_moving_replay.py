import unittest

import cv2
import numpy as np

from .age_provenance import Tags,compare
from .moving_replay import movement,common
from .moving_audit import Q,IDS,schedule,deadline,optics,radio
from .stabilized_eye import Stabilizer,predict
from .test_reference_transfer import camera,horizon


class MovingImages(unittest.TestCase):
    def test_slots(self):
        x=iter([(s,s+10) for s in [0,2,3,5,6]])
        y=iter([(s,s+100) for s in [0,1,2,3,4,6,7]])
        self.assertEqual(list(common(x,y)),[(0,10,100),(2,12,102),(3,13,103),(6,16,106)])
        self.assertEqual(list(common(iter([]),iter([(0,1)]))),[])

    def test_fixed(self):
        lens=camera()
        img=cv2.cvtColor(horizon(),cv2.COLOR_GRAY2BGR)
        stable=Stabilizer(lens)
        out=stable.step(0,img)
        np.testing.assert_array_equal(img[90:630,160:1120],out[90:630,160:1120])
        self.assertFalse(out[:90].any())
        self.assertIsNone(stable.step(1,img))
        self.assertIsNotNone(stable.step(3,img))
        self.assertIsNotNone(stable.step(4,img))
        self.assertIsNone(stable.step(7,img))
        self.assertIsNone(stable.step(9,img*0))
        self.assertIsNone(stable.step(10,img))
        self.assertIsNotNone(stable.step(12,img))
        self.assertIsNone(stable.step(13,img))
        with self.assertRaises(ValueError):
            stable.step(13,img)

    def test_rectification(self):
        lens=camera()
        img=cv2.cvtColor(horizon(),cv2.COLOR_GRAY2BGR)
        fixed=Stabilizer(lens)
        fixed.step(0,img)
        changed=cv2.warpPerspective(img,movement(lens,6.3),(1280,720))
        registered=fixed.step(189,changed)
        self.assertIsNotNone(registered)
        def error(x):
            return cv2.absdiff(x,img)[150:340,250:970].mean()
        self.assertLess(error(registered),error(changed)*.20)
        self.assertTrue(fixed.visible(dict(anchor_px=[640.,360.])))
        self.assertFalse(fixed.visible(dict(anchor_px=[100.,300.])))
        self.assertIsNone(fixed.rectify(img,np.array([[1,0,5000],[0,1,0],[0,0,1.]])@predict(lens,lens,0.)))
        with self.assertRaises(ValueError):
            predict(lens,lens,1.)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            Stabilizer(camera(),0)
        with self.assertRaises(ValueError):
            Stabilizer(camera()).step(1,np.zeros((720,1280,3),np.uint8))
        with self.assertRaises(ValueError):
            Stabilizer(camera()).step(0.,np.zeros((720,1280,3),np.uint8))


class MovingAudit(unittest.TestCase):
    def setUp(self):
        self.axis=np.array([1.,0.,0.])
        self.pos=lambda t:np.column_stack([30.*t,t*0.,t*0.])
        self.x=np.stack([self.pos(Q),np.tile(30.*self.axis,(len(Q),1))],axis=1)
        self.bad=np.zeros(len(Q),bool)
        self.labels=np.full(len(Q),'sample',object)

    def test_queue(self):
        timing=schedule([dict(slot=i,seconds=[.06]) for i in range(450)])
        self.assertAlmostEqual(timing[4,-1],.3)
        x,_,labels=deadline((self.x,self.bad,self.labels),timing)
        self.assertFalse(np.isfinite(x).any())
        self.assertTrue(all(v is None for v in labels))
        with self.assertRaises(ValueError):
            schedule([dict(slot=4,seconds=[.06])]*2)
        with self.assertRaises(ValueError):
            schedule([dict(slot=.5,seconds=[.01])])

    def test_held_no_label(self):
        timing=schedule([dict(slot=i,seconds=[.01]) for i in range(450)])
        self.x[12]=np.nan
        x,_,labels=deadline((self.x,self.bad,self.labels),timing)
        self.assertEqual(labels[11],'sample')
        self.assertIsNone(labels[12])
        np.testing.assert_allclose(x[12,0],self.pos(Q)[12],atol=1.e-7)

    def test_truth_after_selection(self):
        self.x[15]=np.nan
        self.bad[25]=True
        self.labels[35]='other'
        self.labels[45]=None
        counts,values=optics((self.x,self.bad,self.labels),'sample',self.pos,self.axis)
        self.assertEqual([counts[k] for k in ('missing','unsupported','supported','voted','correct')],
                         [1,1,10,9,8])
        np.testing.assert_allclose(values,0.,atol=1.e-7)

    def test_radio_checks(self):
        data=dict(radio((self.x,self.bad,self.labels),'sample',self.pos,self.axis))
        self.assertEqual(data['fresh',0]['ahead'],0)
        self.assertGreater(data['jitter',40]['ahead'],200)
        self.assertGreater(data['jitter',-40]['behind'],200)
        self.bad[:]=True
        unsupported=dict(radio((self.x,self.bad,self.labels),'sample',self.pos,self.axis))
        self.assertEqual(unsupported['fresh',40]['supported'],0)
        row=unsupported['fresh',40]
        self.assertGreater(row['unsupported_alert'],200)
        self.assertEqual(row['unsupported_alert'],row['unsupported'])

    def test_paired_coverage(self):
        base=self.x.copy()
        base[IDS[0],0,0]-=35.
        base[IDS[1]]=np.nan
        self.bad[IDS[2]]=True
        self.x[IDS[4],0,0]+=22.
        before=(base,np.zeros_like(self.bad),self.labels)
        stats,_=optics((self.x,self.bad,self.labels),'sample',self.pos,self.axis,before)
        self.assertEqual([stats[k] for k in ('shared','lost','gained','new_outside20','recovered20')],
                         [10,1,1,1,1])

    def test_constant_shift_equivalence(self):
        t=np.array([2.,3.,4.,5.,6.,10.,11.,12.,13.,14.])
        speed=23.+1.5*t
        d=.1*speed+np.sin(t)
        def solve(gap):
            return compare(gap,speed,t,np.ones_like(t,bool),Tags(.1,1,.05,.3))
        base=solve(d)
        shifted=solve(d+40.*(t>8.))
        np.testing.assert_allclose([base.lower+40.,base.upper+40.],[shifted.lower,shifted.upper])
