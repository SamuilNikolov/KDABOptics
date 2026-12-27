import unittest

import numpy as np

from . import image_bearing as optics
from . import image_scale as scale


def toy():
    table = np.zeros((2,17))
    table[:,0] = [0.,.04]
    table[:,1] = table[:,0]
    table[:,2:7] = [1.,0.,0.,2.,1.]
    table[0,7:12] = [0.,0.,1.,3.,0.]
    slots = table[:,2:].reshape(-1,3,5)
    centre = slots[:,:,:3].copy()
    centre[:,0,:] = optics.unit(np.array([[1.,.05,0.],[1.,.08,0.]]))
    refs = [('clip',table,centre,slots[:,:,4]>0.)]
    camera = np.tile(table,(2,1))
    camera[:,1] += .02
    return (np.array([2,2]),np.array([2,2]),camera,np.zeros((4,19))),refs


class BearingTests(unittest.TestCase):
    def test_all_variants_keep_inputs(self):
        ds,refs = toy()
        original = ds[2].copy()
        variants = dict(optics.interventions(ds,refs))
        self.assertEqual(tuple(variants),optics.VARIANTS)
        for lens,(n,h,c,r) in variants.items():
            self.assertIs(n,ds[0])
            self.assertIs(h,ds[1])
            self.assertIs(r,ds[3])
            np.testing.assert_array_equal(c[:,:2],original[:,:2])
            np.testing.assert_array_equal(c[:,5:],original[:,5:])
            np.testing.assert_allclose(np.linalg.norm(c[:,2:5],axis=1),1.)
        np.testing.assert_array_equal(ds[2],original)
        np.testing.assert_array_equal(variants['centre'][2][:2,2:5],refs[0][2][:,0])

    def test_same_random_draws(self):
        ds,refs = toy()
        views = dict(optics.interventions(ds,refs))
        axis = views['centre'][2][:,2:5]
        def tangent(key):
            ray = views[key][2][:,2:5]
            return ray/(ray*axis).sum(1,keepdims=True)-axis
        for key in ('wide','narrow'):
            np.testing.assert_allclose(tangent(key+'HD'),2.*tangent(key+'UHD'),atol=1.e-12)

    def test_wrong_camera_record(self):
        for k in (0,4,5,6):
            ds,refs = toy()
            ds[2][1,k] += .001
            with self.assertRaises(ValueError):
                optics.check(ds,refs)

    def test_offset_and_poles(self):
        rays = np.eye(3)
        x = optics.jitter(rays,np.ones((3,2)),.01)
        np.testing.assert_allclose(np.linalg.norm(x,axis=1),1.)
        np.testing.assert_allclose((rays*x).sum(1),1./np.sqrt(1.0002))
        y = optics.rotate(rays,np.full(3,np.pi/2.))
        np.testing.assert_allclose(y[0],[0.,1.,0.],atol=1.e-14)
        np.testing.assert_allclose(y[2],[0.,0.,1.])

    def test_invalid_lens(self):
        for fov,width in ((0.,100),(90.,0),(180.,400)):
            with self.assertRaises(ValueError):
                optics.pixel(fov,width)
        with self.assertRaises(ValueError):
            optics.unit(np.zeros((3,3)))

    def test_analytic_signal(self):
        p = np.array([[1000.,0.,0.]])
        v = np.array([[3.,4.,0.]])
        ray = optics.unit(np.array([[1.,.01,0.]]))
        d,k,c,err = scale.projection(p,v,ray)
        self.assertAlmostEqual(err[0],.01)
        for amount in (-10.,10.):
            self.assertAlmostEqual(scale.signal(d,k,c,amount)[0],
                                   .8*amount/(1000.+.6*amount))
        self.assertAlmostEqual(optics.pixel(90.,2000),.001)

    def test_radial_degeneracy(self):
        p = np.array([[1000.,0.,0.]])
        with self.assertRaises(ValueError):
            scale.projection(p,p,optics.unit(p))
        with self.assertRaises(ValueError):
            scale.signal(np.array([10.]),np.array([.3]),np.array([.95]),-20.)

    def test_clip_counts(self):
        _,refs = toy()
        row = optics.diagnostics(refs)[0]
        self.assertEqual(row['target_detections'],2)
        self.assertEqual(row['known'],2)
        self.assertEqual(row['detections'],3)
        self.assertGreater(row['target_p95_deg'],row['target_median_deg'])
