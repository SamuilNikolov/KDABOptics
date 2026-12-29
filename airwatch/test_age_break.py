import unittest
import numpy as np

from .age_break import methods
from .check_age_break import check


class TestAgeBreak(unittest.TestCase):
    def test_unknown_break_covers_all_locations(self):
        rng=np.random.default_rng(196)
        shape=(256,5)
        for at in range(6):
            late=np.arange(5)[None,:]>=at
            delay=np.where(late,rng.random((256,1)),rng.random((256,1)))
            age=.8*rng.random(shape)
            frame=rng.uniform(-.02,.02,shape)
            primary=age+rng.uniform(-.05,.05,shape)
            witness=np.where(rng.random(shape)<.45,np.nan,age+delay+rng.uniform(-.05,.05,shape))
            speed=rng.uniform(8,80,shape)
            delta=rng.uniform(-100,100,shape)
            outputs,count=methods(delta,speed,np.ones(shape,bool),frame,primary,witness,.05)
            truth=np.median(delta+speed*(age+delay),axis=1)
            self.assertTrue((count>=1).all())
            for name in ('split','reserve'):
                self.assertTrue((outputs[name].lower_m<=truth+1.e-8).all())
                self.assertTrue((outputs[name].upper_m>=truth-1.e-8).all())

    def test_pulse_is_not_a_single_change(self):
        z=np.zeros((1,5))
        added=np.array([[0.,1.,1.,1.,0.]])
        def evaluate(w):
            return methods(-40*added,z+40,z==0,z,z,w,.05)
        data,count=evaluate(added)
        self.assertEqual(count[0],0)
        self.assertEqual(data['split'].status[0],2)
        self.assertEqual(data['prefer_tags'].status[0],0)
        data,count=evaluate(np.where(added==1,np.nan,added))
        self.assertEqual(count[0],4)
        self.assertLess(data['split'].upper_m[0],-20.)
        self.assertGreater(data['prefer_tags'].upper_m[0],0.)

    def test_reports(self):
        self.assertEqual(check(),840)
