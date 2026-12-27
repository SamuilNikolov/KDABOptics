import json
import unittest

import numpy as np

from . import optical_fault_trials as trial
from .anchor_floor import pack
from .optical_guard import MODEL,inputs,limits,optical,validate
from .test_anchor import empty
from .test_rebound import track


def scene():
    frames = [dict(t=i/10.,observations=[dict(track=i,ray_enu=[1.,0.,0.])]) for i in range(31)]
    return (None,None,frames,[[i] for i in range(len(frames))],None,[(r['t']+.1,r) for r in frames])


class OpticalFaultTests(unittest.TestCase):
    def test_lag_keeps_arrival_and_moves_labels(self):
        s = scene()
        a = trial.optics(s,1.,'camera_lag',1)
        self.assertEqual(a[3][10],[6])
        self.assertEqual(a[2][10]['t'],1.)
        self.assertEqual(a[2][10]['observations'][0]['track'],6)
        self.assertEqual(a[5][10][0],s[5][10][0])
        self.assertEqual(a[3][:10],s[3][:10])
        self.assertEqual(s[3][10],[10])

    def test_hold_and_yaw(self):
        s = scene()
        frozen = trial.optics(s,1.,'freeze',1)
        self.assertEqual(frozen[3][10:25],[[9]]*15)
        self.assertEqual(frozen[3][25],[25])
        yaw = trial.optics(s,1.,'yaw25',-1)
        self.assertEqual(yaw[3],s[3])
        ray = yaw[2][10]['observations'][0]['ray_enu']
        self.assertAlmostEqual(np.linalg.norm(ray),1.)
        self.assertAlmostEqual(np.rad2deg(np.arctan2(ray[1],ray[0])),-.25)
        self.assertEqual(yaw[2][:10],s[2][:10])
        self.assertEqual(s[2][10]['observations'][0]['ray_enu'],[1.,0.,0.])

    def test_reconstruct_ray_and_detect_freeze(self):
        rows = track(20.,0.)
        rows[10,10:14] = rows[9,10:14]
        q = pack(rows,empty(12),np.array([12]))
        info = optical(rows,q)
        ray = np.array([360.,1000.,0.])
        np.testing.assert_allclose(info['ray'][9],ray/np.linalg.norm(ray))
        np.testing.assert_allclose(info['cross'],0.)
        self.assertTrue(info['frozen'][10])
        rows[10,1] = 1.
        info = optical(rows,pack(rows,empty(12),np.array([12])))
        self.assertFalse(info['frozen'][10])
        self.assertFalse(info['linked'][0])

    def test_veto_and_fixed_budgets_never_increase_a_claim(self):
        spec = json.loads(MODEL.read_text())
        old = validate(spec)
        rows = track(60.,0.)
        packed = inputs(rows,empty(12),np.array([12]))
        d = limits(packed,old,spec,0)
        for tighter,prior in (('veto','original'),('small','original'),('large','small')):
            self.assertTrue(np.all(abs(d[tighter])<=abs(d[prior])))
        with self.assertRaises(ValueError):
            validate(dict(spec,source='unknown'))

    def test_simulator_keeps_noise(self):
        t = np.arange(12.)
        def pos(u):
            return np.column_stack((u*40.,np.zeros((len(u),2))))
        data = dict(pulse=t,point=pos(t)+1.,velocity=np.tile([39.,.1,0.],(12,1)))
        older = trial.older(pos,data,t,6.)
        np.testing.assert_allclose(older['velocity'],data['velocity'])
        np.testing.assert_allclose(older['point'][:,0]-data['point'][:,0],[0.]*6+[-18.]*6)
