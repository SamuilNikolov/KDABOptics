import unittest

import numpy as np

from . import image_guard as model
from . import image_guard_stream as replay
from .test_image_sparse import fixture


class GuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models,cls.band = model.load_models()

    def test_independent_panel(self):
        panels = replay.repeat
        role,start,n = panels.SPLITS[panels.GUARD]
        self.assertEqual((role,n%40),('test',0))
        self.assertNotEqual(model.SALT,model.panel.SALT)
        for key,(_,i,k) in {**panels.SPLITS,**panels.study.SETS}.items():
            if key!=panels.GUARD:
                self.assertTrue(i+k<=start or start+n<=i)

    def test_margins_and_boundaries(self):
        row = np.array([[55.,49.,51.,60.,65.,6.]])
        out = model.margins(row,20.)
        self.assertEqual(tuple(out),model.POLICIES)
        self.assertAlmostEqual(out['padded600'][0],0.)
        self.assertAlmostEqual(out['camera600'][0],0.)
        self.assertAlmostEqual(out['interval'][0],21.)
        self.assertLess(out['padded900'][0],out['padded600'][0])
        row[:,:3] *= -1.
        other = model.margins(row,20.)
        for name in model.POLICIES:
            np.testing.assert_allclose(out[name],other[name])

    def test_same_sign_consistent_demo(self):
        for sign in (1.,-1.):
            r = replay.Reader(self.models,self.band)
            result = replay.stream.replay(r,replay.demo(70.*sign,0.))
            self.assertEqual(result['status'],'discrepancy')
            self.assertAlmostEqual(result['displacement_m'],70.*sign)
            self.assertGreater(result['margin_m'],0.)
            r.reset()
            self.assertIsNone(replay.stream.replay(r,replay.demo(0.,0.)))
        with self.assertRaises(ValueError):
            replay.Reader(self.models,self.band,'invalid')

    def test_guard_limits(self):
        def run(amount,step):
            reader = replay.Reader(self.models,self.band)
            return replay.stream.replay(reader,replay.demo(amount,step))
        self.assertEqual(run(-55.,0.)['status'],'indeterminate')
        self.assertEqual(run(0.,.8)['status'],'indeterminate')
        self.assertEqual(run(0.,.9)['status'],'discrepancy')
        self.assertIsNone(run(70.,.6))
        self.assertAlmostEqual(run(-100.,.6)['displacement_m'],-142.)

    def test_preserves_inputs_and_time_masks(self):
        ds = fixture()
        ds[3][6:,13] = .3
        ds[3][:,8] = ds[3][:,1]
        original = [x.copy() for x in ds]
        for name in model.CHANNELS:
            data,tags = model.sample(ds,name)
            for x,y in zip(original,ds,strict=True):
                np.testing.assert_equal(x,y)
            if name in ('half','jump','reset','extreme','noisy_reset','offset','ramp'):
                np.testing.assert_equal(np.isnan(tags),np.isnan(model.sample(ds,'half')[1]))
            if name=='ramp':
                np.testing.assert_allclose(data[3][6:,13],[0.,.15,.3,.45,.6])
        with self.assertRaises(ValueError):
            model.sample(ds,'bad')

    def test_no_truth_fields(self):
        ds = fixture()
        tag = model.band.sparse.channel(ds,'loss')
        def scan():
            return model.band.first(ds,tag,self.models,additional=model.evidence)
        orig = scan()
        ds[2][:,6] = 0.
        ds[2][:,5] = 200.
        ds[3][:,8:16] = -20.
        for a,b in zip(orig,scan(),strict=True):
            np.testing.assert_array_equal(a['evidence'],b['evidence'])
            for policy in model.POLICIES:
                np.testing.assert_array_equal(model.clearance(a,self.band)[policy],
                                              model.clearance(b,self.band)[policy])

    def test_original_unchanged(self):
        ds = fixture()
        tags = model.band.sparse.channel(ds,'loss')
        decisions = model.band.first(ds,tags,self.models)
        original = model.band.sparse.report.outcomes(decisions)
        out = model.assess(ds,tags,self.models,self.band)
        for side in ('forward','backward'):
            for k in original[side]:
                np.testing.assert_array_equal(original[side][k],out['original'][side][k])
            self.assertFalse(out['padded900'][side]['issued'].any())
            self.assertTrue(out['padded600'][side]['issued'].all())

    def test_sequential(self):
        for policy in ('padded600','both600','interval'):
            stats = replay.verify(fixture(),self.models,self.band,'loss',policy)
            self.assertEqual(stats['accepted'],2)
            self.assertLess(stats['max_margin_error_m'],1.e-6)
