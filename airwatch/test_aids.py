import json
import unittest

import numpy as np

from . import aid_floor as f
from . import aid_trials as s
from .aid_results import score
from .test_anchor import empty
from .test_rebound import track


class AidTests(unittest.TestCase):
    def test_timestamp_attached_to_position(self):
        src = dict(point=np.zeros((4,3)),velocity=np.full((4,3),20.))
        selected = {1:(2.,2.3),2:(3.,3.8),3:(4.,4.6),4:(5.,5.2)}
        d,keep = s.advance(src,selected,{1:2,2:1,3:0,4:3},[3.25,np.nan,1.0,.5])
        self.assertEqual(list(keep),[1,3])
        np.testing.assert_equal(d['point'][:,0],[15.,0.,20.,0.])
        np.testing.assert_equal(src['point'],0.)
        with self.assertRaises(ValueError):
            s.advance(src,selected,{1:1,2:1,3:0,4:3},[None]*4)

    def test_equipment_never_uses_stress_identity(self):
        self.assertEqual(tuple(s.CASES[:4]),f.MODES)
        for case in s.CASES[3:]:
            self.assertEqual(f.equipment(case),'both')
        with self.assertRaises(ValueError):
            f.equipment('bogus')

    def test_projection_center_and_prefix(self):
        r = track(40.,0.)
        q = f.extract(r,empty(12),np.array([12]),True)
        raw = f.extract(r,empty(12),np.array([12]),False)
        np.testing.assert_allclose(q['ray'][0][4:],40.)
        np.testing.assert_allclose(raw['ray'][0]-q['ray'][0],10.)
        self.assertEqual(q['features'].shape,(12,34))
        for clock in (False,True):
            a = f.extract(r,empty(12),np.array([12]),clock)
            r2 = r[:7].copy()
            r2[:,[2,9]] += 1500.
            b = f.extract(r2,empty(7),np.array([7]),clock)
            np.testing.assert_allclose(a['features'][:7],b['features'])

    def test_label_order_and_empty_histories(self):
        ns = np.tile([0,2,1],len(s.CASES)*2)
        ident = np.repeat(np.arange(len(ns)),ns)
        meta = np.c_[ident,ident]
        data = meta,meta*2,meta*3,ns
        a,b,c,n = f.select(data,'camera')
        np.testing.assert_equal(a[:,0],[4,4,5,31,31,32])
        np.testing.assert_equal(b,2*a)
        np.testing.assert_equal(c,3*a)
        np.testing.assert_equal(n,[0,2,1,0,2,1])

    def test_sensor_control_perturbations(self):
        times = np.arange(480)/30.
        raw,corrected,gradual,sparse = s.references(times,5.,'scene',836004,-1)
        self.assertEqual(raw[0],0.)
        self.assertTrue(-.25<=raw[-1]<=-.05)
        self.assertLess(np.median(abs(corrected)),.04)
        self.assertLess(np.median(abs(gradual)),.04)
        self.assertTrue(np.isfinite(sparse).all())

    def test_first_supported_point_error_and_later_excess(self):
        ns = np.array([0,2,1])
        truth = dict(verified=np.ones(3,bool),lag=np.array([1.,2.,1.]),
                     current=np.array([25.,25.,-25.]),low=np.array([0.,0.,-25.]),
                     high=np.array([25.,25.,0.]))
        parts = np.array([34.,25.,-25.]),0.,1.,np.ones(3,bool)
        r = score(np.array([12.,20.,-30.]),parts,ns,truth,np.array([25.]),10.)
        self.assertEqual(r['within5'][0],0)
        self.assertEqual(r['within10'][0],1)
        self.assertEqual(r['sum_error'][0],9.)
        self.assertEqual(r['excessive'][0],1)
        self.assertEqual(r['seen'][0],2)

    def test_stress_does_not_relax_limits(self):
        spec = f.validate(json.loads(f.MODEL.read_text()))
        q = f.extract(track(60.,0.),empty(12),np.array([12]),True)
        with self.assertRaises(ValueError):
            f.limits(q,spec,'camera',0,True)
        for j in range(2):
            simple = f.limits(q,spec,'both',j)
            stress = f.limits(q,spec,'both',j,True)
            for key in f.METHODS:
                self.assertLessEqual(spec['cuts']['both'][key][j],spec['cuts']['stress'][key][j])
                self.assertTrue((abs(simple[key])>=abs(stress[key])).all())
        spec['weights']['clock']['learn_step']['sd'][0] = 0.
        with self.assertRaises(ValueError):
            f.validate(spec)
