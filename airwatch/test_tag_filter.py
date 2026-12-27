import unittest

import numpy as np

from .tag_filter import Age,mixture
from .tag_filter_trials import filtered
from .tag_filter_results import summarize
from .tag_filter_timing import phases,summarize as timing


class FilterTests(unittest.TestCase):
    def test_change_window_and_matched_releases(self):
        windows = phases(np.array([-1.,0.,1.99,2.]))
        np.testing.assert_equal(windows['transition'],[False,True,True,False])
        total = sum(v.astype(int) for k,v in windows.items() if k!='all')
        np.testing.assert_equal(total,np.ones(4))
        samples = {(50,'direct','all'):[np.array([-50.,20.])]*10,
                   (50,'mixture','all'):[np.array([-10.,10.])]*10}
        base,filtered_result = list(timing(samples))
        self.assertEqual(base['mae_ms'],35.)
        self.assertEqual(filtered_result['reduction_ms'],25.)
        self.assertEqual(filtered_result['reduction_se'],0.)
        samples[50,'mixture','all'][2] = np.zeros(1)
        with self.assertRaises(ValueError):
            list(timing(samples))

    def test_future_measurements_cannot_change_prefix(self):
        stamp = np.arange(6.)-np.array([.4,.1,.3,.7,1.1,1.3])
        keep = {i:(float(i),float(i)+.01) for i in range(6)}
        for method in ('direct','smooth','mixture'):
            full = filtered(keep,range(6),stamp,method)
            shorter = filtered(dict(list(keep.items())[:4]),range(6),stamp[:4],method)
            np.testing.assert_allclose(full[:4],shorter)

    def test_single_posterior(self):
        x = .2
        noise = np.array([.05,.20,.50])**2
        prior = .55**2+.12**2
        total = prior+noise
        w = np.exp(-.5*(x-.7)**2/total)/np.sqrt(total)
        expected = np.average(.7+(x-.7)*prior/total,weights=w)
        self.assertAlmostEqual(mixture([x]),expected)
        self.assertAlmostEqual(mixture([.7]*12),.7)
        with self.assertRaises(ValueError):
            mixture([.7]*13)

    def test_persistent_step_and_observation_order(self):
        a = Age('mixture')
        y = [i-a.update(i,i-x) for i,x in enumerate([.20]*6+[1.25]*6)]
        self.assertLess(abs(y[-1]-1.25),.04)
        with self.assertRaises(ValueError):
            a.update(11.,10.)
        self.assertIsNone(a.update(12.,-3.))
        self.assertAlmostEqual(20.-a.update(20.,19.7),mixture([.3]))
        self.assertEqual(len(a.history),1)

    def test_no_missing_or_duplicate_tags(self):
        keep = {1:(1.,1.3),2:(2.,2.3)}
        tags = np.array([.8,1.4,2.])
        out = filtered(keep,{1:0,2:1},tags,'direct')
        np.testing.assert_equal(out,[.8,1.4,np.nan])
        out = filtered(keep,{1:0,2:1},tags,'smooth')
        self.assertAlmostEqual(out[1],2.-(.2+.45*.4))
        with self.assertRaises(ValueError):
            filtered(keep,{1:0,2:0},tags,'mixture')

    def test_paired_differences(self):
        n = np.ones(10,int)
        base = dict(triplets=n,eligible=2*n,claimed=2*n,supported=n,by6=n,within5=n,
                    control=n*0,any_excess=n*0,excessive=n*0,seen=n,opportunities=4*n,sum_error=n)
        records = {(50,'direct','guard','joint'):(1.,base),
                   (50,'smooth','guard','joint'):(2.,dict(base,seen=2*n,supported=2*n))}
        a,b = list(summarize(records))
        self.assertEqual(a['seen_pp'],0.)
        self.assertEqual(b['supported_pp'],50.)
        self.assertAlmostEqual(b['seen_pp'],33.3333)
        self.assertEqual(b['mae_m'],.5)
