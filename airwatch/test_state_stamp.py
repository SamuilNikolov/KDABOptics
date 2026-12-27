import gzip
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from .freshness_trials import draw
from .revision_trials import clips
from .state_stamp import LagFilter,project
from .state_stamp_results import summary
from .state_stamp_trials import (CASES,METHODS,SHAPE,conditions,decode,design,
                                 prepare,stamps,trial)


class MeasurementClockTests(unittest.TestCase):
    def test_signed_prediction_and_no_tag(self):
        v = np.array([40.,0.,2.])
        p = np.array([100.,50.,90.])
        np.testing.assert_allclose(project(p,v,12.,11.5),p+.5*v)
        np.testing.assert_allclose(project(p,v,12.,12.1),p-.1*v)
        np.testing.assert_allclose(project(p,v,12.,None),p)
        for bad in (np.nan,9.,13.):
            with self.assertRaises(ValueError):
                project(p,v,12.,bad)

    def test_hold_expiry_and_clock_jump(self):
        lag = LagFilter()
        self.assertIsNone(lag.observe(0.,None))
        self.assertEqual(lag.observe(1.,.75),.75)
        self.assertAlmostEqual(lag.observe(2.,1.65),1.695)
        self.assertAlmostEqual(lag.observe(3.,None),2.695)
        self.assertAlmostEqual(lag.observe(4.,None),3.695)
        self.assertIsNone(lag.observe(5.,None))
        self.assertEqual(lag.observe(6.,5.75),5.75)
        self.assertEqual(lag.observe(7.,6.25),6.25)
        with self.assertRaises(ValueError):
            lag.observe(7.,6.)

    def test_no_future_and_repeat(self):
        data = dict(point=np.zeros((3,3)),velocity=np.ones((3,3)))
        selected = {2:(1.,1.1),4:(2.,2.1)}
        lookup = {2:0,4:1,6:2}
        rows = prepare(data,selected,lookup,[.7,1.9,None],True)
        future = prepare(data,{**selected,6:(3.,3.2)},lookup,[.7,1.9,2.1],True)
        np.testing.assert_array_equal(rows['point'][:2],future['point'][:2])
        np.testing.assert_array_equal(data['point'],0.)
        with self.assertRaises(ValueError):
            prepare(data,selected,{2:0,4:0},[.7,1.9,None],False)

    def test_paired_counterfactuals(self):
        scene = draw('cross_40_750',804000,None,None)
        baseline,older,clear,drift,partial,outage,jitter = conditions(scene,'cross_40_750',804000)
        self.assertEqual(older[3],baseline[3])
        self.assertEqual(older[3],drift[3])
        np.testing.assert_array_equal(older[2]['point'],drift[2]['point'])
        np.testing.assert_array_equal(older[2]['point'],partial[2]['point'])
        np.testing.assert_array_equal(older[2]['point'],outage[2]['point'])
        np.testing.assert_array_equal(partial[2]['velocity'],baseline[2]['velocity'])
        args = older[-1]
        pulse,actual = args[:2]
        np.testing.assert_array_equal(stamps(*args,'pulse'),pulse)
        np.testing.assert_array_equal(stamps(*args,'ideal'),actual)
        np.testing.assert_allclose(stamps(*args,'ms100')-actual,2*(stamps(*args,'ms50')-actual))
        self.assertTrue((actual<pulse).all())
        self.assertTrue((actual<=baseline[-1][1]).all())
        self.assertTrue((clear[-1][1]<=baseline[-1][1]).all())
        self.assertIsNone(trial(scene,'cross_40_750',804000,'dev',lambda:True))
        self.assertEqual(len({design('dev',804000+i) for i in range(12)}),12)

    def test_integrity_and_shapes(self):
        zeros = np.zeros((len(clips('train')),*SHAPE),dtype='<f4')
        raw = zeros.tobytes()
        with TemporaryDirectory() as temp:
            path = Path(temp)/'test.gz'
            path.write_bytes(gzip.compress((1).to_bytes(8,'little')+sha256(raw).digest()+raw))
            np.testing.assert_array_equal(decode(path,1,'train'),zeros)
            with self.assertRaises(ValueError):
                decode(path,2,'train')
        with self.assertRaises(ValueError):
            list(summary(zeros[None],'dev'))

    def test_control_suppression_and_direction(self):
        batch = np.zeros((24,len(clips('train')),*SHAPE))
        for i in range(24):
            m,_ = design('dev',804000+i)
            batch[i,:,0,:3,1] = [1,1,0,3,m,m,40,2]
            batch[i,:,0,:3,2] = [1,1,0,3,m,-m,40,2]
        batch[:,:,0,0,0,0] = 1
        batch[:,:,0,2,1,2] = 1
        picked = {r['method']:r for r in summary(batch,'dev') if r['case']==CASES[0]
                  and r['size_m']=='all' and r['horizon_s']==3.5}
        n = 24*len(clips('train'))
        self.assertEqual(set(picked),set(METHODS))
        self.assertEqual(picked['raw']['false'],n)
        self.assertEqual(picked['raw']['paired'],0)
        self.assertEqual(picked['ideal']['paired'],0)
        p = picked['pulse']
        self.assertEqual((p['ahead'],p['behind'],p['paired']),(n,0,n))
        self.assertEqual((p['change_pp'],p['change_se_pp'],p['false_pp']),(50.,0.,-100.))
        self.assertEqual(p['common_delta_m'],0.)
