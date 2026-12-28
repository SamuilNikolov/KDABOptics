import unittest
from types import SimpleNamespace

import numpy as np

from .live_capture import layout, ready, split
from .live_pair import BufferTracker, assess
from .stereo_acquisition import estimate
from .test_stereo_acquisition import scenario


class LivePair(unittest.TestCase):
    def test_replay_agreement(self):
        for case in ('intact','late_both','loss','gap_b','restart_a'):
            a,b=scenario(case)
            end,_,(xyz,v,ok,_)=estimate(a,b,'buffer')
            engine=BufferTracker(a[0],b[0])
            sa,sb=[{r['slot']:r['detections'] for r in c[2]['samples']} for c in (a,b)]
            for s in range(480):
                result=engine.step(s,sa.get(s,[]),sb.get(s,[]))
                if s%3 or not 45<=s<=435:
                    self.assertIsNone(result)
                    continue
                j=(s-45)//3
                if ok[j]:
                    np.testing.assert_allclose(result,[xyz[j],v[j]],atol=1.e-6)
                else:
                    self.assertIsNone(result)
            self.assertEqual(engine.lock_slot,end)

    def test_missing_boundary(self):
        a,b=scenario('intact')
        engine=BufferTracker(a[0],b[0])
        for s in list(range(60))+[63]:
            rows=[c[2]['samples'][s]['detections'] for c in (a,b)]
            result=engine.step(s,*rows)
        self.assertEqual(engine.lock_slot,60)
        self.assertIsNotNone(result)
        with self.assertRaises(ValueError):
            engine.step(63,*rows)
        with self.assertRaises(ValueError):
            engine.step(64,2*rows[0],rows[1])

    def test_conflict_no_output(self):
        a,b=scenario('intact',taxi=22)
        engine=BufferTracker(a[0],b[0])
        for s in range(240):
            rows=[c[2]['samples'][s]['detections'] for c in (a,b)]
            self.assertIsNone(engine.step(s,*rows))
        self.assertIsNone(engine.key)

    def test_pose_check(self):
        poses=layout('roll42')
        self.assertAlmostEqual(np.linalg.norm(poses[0][0]-poses[1][0]),20.*np.sqrt(2))
        cameras={}
        for i,(eye,heading,pitch,fov) in enumerate(poses):
            h,p=np.deg2rad([heading,pitch])
            forward=[np.sin(h)*np.cos(p),np.cos(h)*np.cos(p),np.sin(p)]
            cameras['cam'+str(i)]=dict(enu=eye,forward=forward,height=720,fov=fov,projection=1)
        m=dict(cameras=cameras,settled=True,active_sensors=2,step_hz=30,edge=1280)
        self.assertTrue(ready(m,poses))
        self.assertFalse(ready(dict(m,active_sensors=1),poses))
        with self.assertRaises(ValueError):
            ready(dict(m,aircraft={}),poses)
        cameras['cam1']['forward'][0]+=.02
        self.assertFalse(ready(m,poses))

    def test_pair_crop(self):
        raw=np.arange(16*32*3).reshape((16,32,3))
        frame=SimpleNamespace(meta=dict(edge=16),bgr=raw)
        a,b=split(frame,None)
        np.testing.assert_equal(a,raw[3:12,:16])
        np.testing.assert_equal(b,raw[3:12,16:])
        frame.bgr=raw[:,:16]
        with self.assertRaises(ValueError):
            split(frame,None)

    def test_real_clocks(self):
        rows=[[0,1,1.,1.02,1.021,1.04],[2,3,1.06,1.09,1.10,1.18]]
        r=assess(rows)
        self.assertEqual((r['late_33'],r['late_100'],r['serial_gaps']),(2,1,1))
        self.assertEqual(r['missing'],478)
        self.assertEqual(r['max_ms'],120.)
        for bad in (rows[::-1],rows[:1],[rows[0],rows[0]],
                    [rows[0],[1,2,2.,2.1,2.,2.3]]):
            with self.assertRaises(ValueError):
                assess(bad)
