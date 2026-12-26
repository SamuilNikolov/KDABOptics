import unittest
import numpy as np

from .forward_report import COLUMNS,OBSERVABLE,score,summarize
from .forward_run import SHAPE,BLOCK
from .velocity_fit import METHODS


def example(size):
    a = np.zeros(SHAPE,dtype=np.float32)
    for key in ('active','link'):
        a[:,:,1:,:,COLUMNS.index(key)] = 1.
    a[:,:,1:,:,COLUMNS.index('optical_mps')] = .25
    for key in METHODS:
        a[:,:,1,:,COLUMNS.index(key)] = size
        a[:,:,2,:,COLUMNS.index(key)] = -size
    return a


class ForwardReportTests(unittest.TestCase):
    def test_optical_speed_and_distance_never_alias(self):
        from .forward_run import outcome
        from .test_velocity_fit import fixture
        first,update,history = fixture()
        first.update(speed=47.,z=5.,scatter=1.)
        update.update(sigma_m=4.,available_s=15.)
        first.update(decision=15.)
        row = outcome(dict(first=first,updates=[update]*3,audit=history,
                           early=False,verified=True,delay=3.))
        self.assertAlmostEqual(row[0,COLUMNS.index('optical_mps')],2.,delta=.15)
        self.assertAlmostEqual(row[0,COLUMNS.index('optical')],25.,delta=1.)

    def test_signs_link_and_control(self):
        a = example(25.)
        a[0,:,0,:,COLUMNS.index('active')] = 1.
        a[1,:,2,:,COLUMNS.index('link')] = 0.
        a[2,:,1,:,COLUMNS.index('early')] = 1.
        a[3,:,1,1,COLUMNS.index('optical')] = -25.
        def observe(x):
            self.assertEqual(set(x),set(OBSERVABLE))
            self.assertFalse(set(x)&{'active','link','early','latency','seed','size','name','case'})
            return {'optical':x['optical']}
        _,r = next(score(a,25.,1,observe))
        for key,expected in [('eligible',2*SHAPE[0]-4),('false',1),('lost',1),
                             ('accurate',2*SHAPE[0]-5),('sign_loss',1)]:
            self.assertTrue((r[key]==expected).all(),key)

    def test_balanced_paired_gain(self):
        a = example(25.)
        a[:,:,2,:,COLUMNS.index('combined')] = -80.
        rows = summarize(((i,a) for i in range(BLOCK*2)),BLOCK*2)
        r = next(r for r in rows if r['model']=='combined' and r['size']==25)
        self.assertEqual(r['pp'],-50.)
        self.assertEqual(r['se_pp'],0.)
        self.assertEqual(r['lost'],6*SHAPE[0])
        with self.assertRaises(ValueError):
            list(summarize([],BLOCK+1))
