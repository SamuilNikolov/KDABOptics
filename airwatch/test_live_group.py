from unittest.mock import patch
import unittest

import numpy as np

from .live_delivery import dispatch, select_motion
from .live_group import exclusive, GroupTracker
from .test_stereo_acquisition import scenario
from .test_tower import metadata
from .tower import Recognition


class GroupReplay(unittest.TestCase):
    def test_separate_candidates(self):
        self.assertEqual(exclusive({(1,2):40,(3,4):40}),[(1,2),(3,4)])
        self.assertEqual(exclusive({(1,2):40,(1,3):40,(4,5):29}),[])
        self.assertEqual(exclusive({(1,3):30,(2,3):20}),[(1,3)])
        self.assertEqual(exclusive({(1,3):30,(2,3):21}),[])

    def test_joint_trajectory(self):
        a,b=scenario('intact',taxi=7.)
        g=GroupTracker(a[0],b[0])
        for s in range(64):
            rows=[eye[2]['samples'][s]['detections'] for eye in (a,b)]
            outputs=g.step(s,*rows)
            if s<60:
                self.assertEqual(outputs,[])
        self.assertEqual(set(g.tracks),{(1,1),(2,2)})
        np.testing.assert_allclose([o['prediction'][1,0] for o in outputs],[30.,7.])
        with self.assertRaises(ValueError):
            g.step(64,2*rows[0],rows[1])

    def test_no_reuse_of_partner(self):
        a,b=scenario('restart_a')
        g=GroupTracker(a[0],b[0])
        for s in range(170):
            left,right=[eye[2]['samples'][s]['detections'] for eye in (a,b)]
            if s>=75:
                left=[dict(row,track=7) for row in left]
            outputs=g.step(s,left,right)
        self.assertEqual(set(g.tracks),{(1,1)})
        self.assertFalse(outputs[0]['matched'])
        self.assertIsNone(outputs[0]['prediction'])

    def test_preload_has_no_pixel_history(self):
        m=metadata()
        with patch('airwatch.tower.Network'),patch('airwatch.tower.Analyzer') as ctor:
            tracker=Recognition('bundled')
            self.assertTrue(tracker.prepare(m))
            self.assertIsNone(tracker.last)
            ctor.return_value.step.assert_not_called()
            tracker.step(m,np.zeros((720,1280,3),np.uint8))
            self.assertEqual(ctor.call_count,1)
            self.assertEqual(ctor.return_value.step.call_count,1)
            with self.assertRaises(ValueError):
                tracker.prepare(dict(m,aircraft={}))

    def test_fast_streak(self):
        def fit(v):
            return dict(prediction=np.array([[0,0,0],[v,0,0]]))
        a={60:fit(20),63:fit(19),66:fit(5),69:fit(15),72:fit(20),75:fit(18)}
        self.assertEqual(select_motion({1:a}),(1,75))
        self.assertEqual(select_motion({1:a,2:a}),(None,None))
        self.assertEqual(select_motion({1:a,2:{75:fit(20)}}),(None,None))

    def test_delivery_deadlines(self):
        t=np.arange(131)*.1
        timing=[(45+i*3,10+i,s,s+.03,s+.04,s+.07) for i,s in enumerate(t)]
        xyz=np.stack((20.*t,t*0,t*0),axis=-1)
        v=np.tile([20.,0.,0.],(len(t),1))
        ok=np.ones(len(t),bool)
        ok[1:4]=False
        wrong=t==0
        data=xyz,v,ok,wrong
        out,age=dispatch(timing,data,'latest')
        self.assertFalse(out[2][0])
        self.assertTrue(out[3][2])
        self.assertFalse(out[2][3])
        self.assertFalse(out[2][4])
        self.assertAlmostEqual(age[5],.1)
        self.assertAlmostEqual(out[0][5,0],8.)
        out,age=dispatch(timing,data,'project')
        self.assertAlmostEqual(out[0][5,0],10.)
        out,age=dispatch(timing,data,'hold100')
        self.assertTrue(out[2][0])
        self.assertEqual(age[0],0.)
        with self.assertRaises(ValueError):
            dispatch(timing[1:],data,'wait')
