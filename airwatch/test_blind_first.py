import unittest
import numpy as np

from . import blind_first as m


class FirstTests(unittest.TestCase):
    def sample(self):
        i = np.arange(160)
        return dict(indices=i,low=i-2.,high=i+2.,actual=i,verified=np.ones(len(i),bool),
                    pair=i-15.,unit=i*0.+20.,speed=np.where(i%4<2,10.,50.),
                    floor=np.where(i%2==0,-15.,15.),
                    prediction=np.column_stack((i-1.,i,i+1.)))

    def test_rank_and_empty_bin(self):
        self.assertEqual(m.threshold(np.arange(99.)),89.)
        with self.assertRaises(ValueError):
            m.threshold(np.arange(9.))

    def test_calibrate_every_stratum(self):
        sample = self.sample()
        cuts = m.calibrate(sample)
        self.assertEqual(cuts['pair'],[17.])
        self.assertEqual(cuts['median'],[2.])
        self.assertEqual(len(cuts['stratified']),4)
        for key in m.METHODS:
            a,mid,b = m.intervals(sample,key,cuts)
            self.assertTrue((a<=sample['low']+1.e-6).all())
            self.assertTrue((b>=sample['high']-1.e-6).all())
        with self.assertRaises(ValueError):
            m.intervals(sample,'speed',{'speed':[-1.]})

    def test_evaluation_labels_do_not_affect_predictions(self):
        sample = self.sample()
        cuts = m.calibrate(sample)
        altered = dict(sample,low=sample['low']-100.,high=sample['high']+100.,
                       actual=-sample['actual'],verified=~sample['verified'])
        for k in m.METHODS:
            before = m.intervals(sample,k,cuts)
            after = m.intervals(altered,k,cuts)
            np.testing.assert_allclose(before,after)
            result = m.report(altered,k,cuts,np.ones(160,bool))
            self.assertEqual(result['issued'],160)
            self.assertEqual(result['covered'],0)
            self.assertEqual(result['unverified'],160)
