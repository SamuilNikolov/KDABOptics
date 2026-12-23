import unittest

import numpy as np

from .check_elevation import counts
from .elevation_report import grade, summarize
from .elevation_trial import perturbation


def result(c, h, target, link='verified'):
    return dict(case=c, duration=6, sigma=3., link=link, expected_m=target,
                fit=dict(status='estimated', estimate_m=h, base_m=3., sensitivity=.02,
                         critical_m=max(0., (abs(h)-3.)/.02)))


class ElevationCampaignTests(unittest.TestCase):
    def test_decouple_depth_from_height(self):
        rays = np.array([[3., 4., 1.], [5., -12., 6.]])
        for sign in (-1,1):
            a,b,c = [perturbation(rays,k,sign) for k in ('ground150','up_ground150','up_reverse150')]
            np.testing.assert_allclose(np.linalg.norm(a,axis=1),150.)
            np.testing.assert_allclose(a[:,2],0.)
            np.testing.assert_allclose(a[:,:2],b[:,:2])
            np.testing.assert_allclose(b[:,2],10.*sign)
            np.testing.assert_allclose(b[:,2],-c[:,2])
            np.testing.assert_allclose(a[:,:2],c[:,:2])

    def test_control_and_unverified_support(self):
        trials = []
        for link,base,h in [('verified',0.,-10.),('verified',6.,-10.),
                            ('unknown',0.,-10.),('verified',0.,10.)]:
            rows = [result('ground150',base,0.),result('up_reverse150',h,-10.,link)]
            trials.append(list(grade(rows,'recorded',50.))[1])
        a = summarize(trials)
        self.assertEqual([a[k] for k in ('raw','confirmed','signed','paired','paired_within_2m')],
                         [4,3,2,1,1])
        self.assertEqual(a['covered'],2)
        item = dict(case='up_reverse150',**a)
        counts(item,4,{'up_reverse150':'ground150'})
        with self.assertRaises(ValueError):
            counts(dict(item,paired=3),4,{'up_reverse150':'ground150'})

    def test_zero_or_missing_support(self):
        r = result('noisy',0.,0.,'unavailable')
        r['fit'] = dict(status='unavailable')
        a = summarize(list(grade([r],'recorded',50.)))
        self.assertEqual(a['valid'],0)
        self.assertIsNone(a['error_m_p50'])
        with self.assertRaises(ValueError):
            list(grade([r,r],'recorded',50.))
        with self.assertRaises(KeyError):
            list(grade([result('up10',10.,10.)],'recorded',50.))
