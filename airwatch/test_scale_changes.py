import unittest
import numpy as np

from .scale_changes import compare,unexplained,LIMITS
from .scale_controls import previous,Fleet,packets,validate,replay,summarize


class ScaleTests(unittest.TestCase):
    def test_minimum_distance_with_zero_and_sign_flip(self):
        a = np.array([[1.,2.],[8.,0.],[2.,0.],[-7.,1.],[0.,9.]])
        b = np.array([[0.,0.],[3.,0.],[3.,0.],[6.,0.],[4.,0.]])
        np.testing.assert_allclose(unexplained(a,b),[np.sqrt(5),5.,0.,np.sqrt(17),9.])

    def test_irregular_step_and_truncation(self):
        t = np.arange(80)*.2
        r = np.tile([0.,1.,0.],(80,1))
        p = np.tile(1500.*r,(6,1,1))
        p[:,40:,0] += np.array([10.,12.5,14.,16.,25.,50.])[:,None]
        p[1,:,0] += 8.
        a = compare(t,r,p)
        self.assertTrue(a[2]['original'].any())
        self.assertTrue((a[2]['fixed12']&~a[2]['guard12']).any())
        for stop in (41,44,47,53):
            b = compare(t[:stop],r[:stop],p[:,:stop])
            for k in LIMITS:
                np.testing.assert_array_equal(a[2][k][:,:stop],b[2][k])

    def test_reset_pairs_and_control_reproduction(self):
        f = Fleet()
        s = dict(actor='DA62',repeat=2,profile='reset_switch')
        seq = list(packets(f,**s))
        low = list(packets(f,**dict(s,profile='reset3')))
        high = list(packets(f,**dict(s,profile='reset6')))
        for i,p in enumerate(seq):
            ref = high if p.stamp%60>=30. else low
            np.testing.assert_array_equal(p.point,ref[i].point)
        a = summarize(seq,*replay(seq))
        b = previous.summarize(seq,*previous.replay(seq))
        validate(s,a)
        for k,m in [('none','angle60'),('strict5','strict5'),('cautious14','cautious14')]:
            for field in ('active','starts','clusters'):
                self.assertEqual(a['methods']['original_'+k][field],b['methods'][m][field])
        a['methods']['original_none']['levels'] += 1
        with self.assertRaises(ValueError):
            validate(s,a)
