from copy import deepcopy
import unittest

import numpy as np

from .recorded_region import CASES,METHODS,estimate,recorded_feed,reference,score
from .recorded_region_campaign import validate


def fixture():
    t = np.arange(80)/5.
    p = np.stack([0.*t,1000.+30.*t,0.*t],axis=1)
    state = (t,t,p,p-[0.,6.,0.],np.tile([0.,1.,0.],(80,1)),np.tile([1.,0.,0.],(80,1)),
             np.zeros_like(p),np.zeros(80,dtype=bool))
    obs = dict(eye_enu=[0.,0.,0.],ray_enu=[0.,1.,0.],track=3)
    frames = [dict(t=i/30.,observations=[obs]) for i in range(480)]
    return dict(optical=frames,targets=[['DA42'] for i in frames],actor='DA42'),state


def replay(clip,state,case,method='nominal'):
    feed,delta = recorded_feed(state,case,1)
    history = estimate(clip['optical'],feed,method)
    truth = reference(state,delta,case)
    return dict(case=case,method=method,**score(clip,state,truth,history))


class RecordedRegionTests(unittest.TestCase):
    def test_interval_denominators(self):
        clip,state = fixture()
        rows = [replay(clip,state,c,m) for c in CASES for m in METHODS]
        validate({},rows)
        by_key = {(r['case'],r['method']):r for r in rows}
        for c in ('noisy','radial150','delay'):
            row = by_key[c,'nominal']
            self.assertIsNone(row['raw_s'])
            self.assertEqual(row['counts']['verified'],45)
            self.assertEqual(row['late_lower_m'],0.)
        hit = by_key['side25','nominal']
        self.assertEqual(hit['late_truth_m'],25.)
        self.assertLess(hit['late_lower_m'],25.)
        self.assertGreater(hit['late_upper_m'],25.)
        self.assertIsNotNone(hit['verified_s'])
        self.assertGreater(by_key['side25','minimum']['counts']['calibrating'],0)
        for k,v in [('late_n',21),('counts',{}),('early',True),('verified_s',999.)]:
            bad = deepcopy(rows)
            bad[-1][k] = v
            with self.subTest(k=k),self.assertRaises(ValueError):
                validate({},bad)

    def test_prior_vote_and_no_retry(self):
        clip,state = fixture()
        prior = replay(clip,state,'side25')
        end = int(round(30*(7.+prior['raw_s'])))
        # The oldest sample of the previous vote falls just outside the
        # current two-second support. It still invalidates the first alert.
        for value,key in [('DA62','wrong'),(None,'unknown')]:
            clip['targets'][end-66] = [value]
            r = replay(clip,state,'side25')
            self.assertEqual(r['raw_s'],prior['raw_s'])
            self.assertGreater(r['counts'][key],0)
            self.assertIsNone(r['verified_s'])
            self.assertGreater(r['counts']['verified'],30)
