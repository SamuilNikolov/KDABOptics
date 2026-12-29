from types import SimpleNamespace
import unittest

import numpy as np

from .anchor_offsets import features,train
from .anchor_study import smooth
from .check_anchor_comparison import check


class AnchorComparisonTests(unittest.TestCase):
    def setUp(self):
        self.lens=SimpleNamespace(f=400.,center=np.array([20.,20.]))
        self.p=np.array([[15.,18.,21.,9.,50.,20.],[16.,21.,15.,11.,44.,25.]])
        x=features(self.p,self.lens)
        self.sets=[('a',0,x,np.full((2,2),.1)),('b',0,x,np.full((2,2),.2)),
                   ('held',0,x,np.full((2,2),20.))]

    def test_release(self):
        self.assertEqual(check(),448)

    def test_independent_of_held_targets(self):
        fit,n=train(self.sets,'held')
        self.assertEqual(n,(2,2,2,4))
        self.assertTrue(np.allclose(fit.offset,[.15,.15]))
        self.assertEqual(fit.export(),train(self.sets[:2],'held')[0].export())
        with self.assertRaises(ValueError):
            train(self.sets[:1],'held')

    def test_repeated_layouts_do_not_change_type_mass(self):
        fit,n=train(self.sets+[self.sets[0]]*4,'held')
        self.assertTrue(np.allclose(fit.offset,[.15,.15]))
        self.assertEqual(n,(2,2,6,12))

    def test_coordinate_choices_and_truth_separation(self):
        fit=train(self.sets,'held')[0]
        for name,columns in [('anchor',[0,1]),('center',[2,3]),('center_x',[2,1])]:
            np.testing.assert_equal(fit.predict(self.p,self.lens,name),self.p[:,columns])
        np.testing.assert_equal(fit.predict(self.p,self.lens,'ridge_x')[:,1],self.p[:,1])
        with self.assertRaises(ValueError):
            fit.predict(self.p,self.lens,'projected')
        bad=self.p.copy()
        bad[0,-1]=0
        with self.assertRaises(ValueError):
            features(bad,self.lens)

    def test_never_start_earlier_or_use_future_fixes(self):
        slots=np.arange(200)
        pts=np.column_stack((slots/3.,slots*0.,slots*0.))
        valid=np.ones(len(slots),bool)
        frames=set(slots)-{66}
        a,status=smooth(slots,pts,valid,frames,60)
        self.assertEqual(status[0][0],'before_lock')
        self.assertEqual(status[7][0],'no_image')
        self.assertAlmostEqual(a[5,0,0],20.)
        pts[61:,0]+=900.
        b,_=smooth(slots,pts,valid,frames,60)
        np.testing.assert_equal(a[:6],b[:6])
        valid[:]=False
        self.assertTrue(np.isnan(smooth(slots,pts,valid,frames,60)[0]).all())
