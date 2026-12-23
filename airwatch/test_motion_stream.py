import json
import unittest
import numpy as np

from .gap_evidence import Packet
from .gate_stream import Stream
from .motion_stream import LENGTH,POLICY,Readout,estimate
from .receiver import Receiver
from .test_change_stream import changed
from .test_noise_fit import sample
from .test_receiver import values
from .test_receiver_gap import masked


class StreamMotionTests(unittest.TestCase):
    def test_receiver_opt_in(self):
        for events,interrupted in ((changed(),False),(masked(),True)):
            rows = list(Receiver('A',motion_fit=True).run(events))
            json.dumps(rows,allow_nan=False)
            official = list(Receiver('A',gate=POLICY).run(events))
            out = [r.pop('motion_fit') for r in values(rows,'reports') if 'motion_fit' in r]
            self.assertEqual(rows,official)
            if not interrupted:
                self.assertEqual(out[0]['split_s'],4.)
                self.assertEqual(out[0]['last_s'],4.6)
                np.testing.assert_allclose(out[0]['right_up_m'],[0.,40.],atol=1.e-5)
            else:
                self.assertEqual(out[0],dict(status='level_unchanged'))
        with self.assertRaises(ValueError):
            Receiver('A',gate='strict5_raw12',motion_fit=True)

    def history(self,lag=.02):
        t,u,x,_ = sample()
        x = x+np.random.default_rng(177).normal(size=x.shape)
        fits,splits,w = estimate(t,u,x,t+.02)
        out = dict(active=True,source='jump',split_s=splits[0],right_up_m=fits['linked'][0])
        gate,fit = Stream(POLICY),Readout()
        for j in range(LENGTH):
            o = dict(track=7,eye_enu=[0.,0.,0.],ray_enu=u[0,j])
            p = Packet(t[0,j],t[0,j]+lag,x[0,j],j,o,2)
            gate.history.push(p,False)
            if j<LENGTH-1:
                self.assertIsNone(fit.push(p,gate,dict(active=False)))
        return gate,fit,p,out,fits['persistent'][0],w[0]

    def test_matches_batch_and_recovers_after_gap(self):
        for change in ('missing','camera','track','segment','time'):
            gate,fit,p,out,v,w = self.history()
            row = fit.push(p,gate,out)
            np.testing.assert_allclose(row['right_up_m'],v)
            self.assertAlmostEqual(row['jitter_weight'],w)
            o = dict(p.observation)
            if change=='camera':
                o['eye_enu'] = [1.,0.,0.]
            if change=='track':
                o['track'] = 9
            q = Packet(p.stamp+(.4 if change=='time' else .2),p.available+.2,
                       p.point,18,None if change=='missing' else o,3 if change=='segment' else 2)
            gate.history.push(q,False)
            self.assertEqual(fit.push(q,gate,out)['status'],'insufficient_history')
            self.assertEqual(len(fit.times),0 if change=='missing' else 1)

    def test_mismatched_or_stale(self):
        gate,fit,p,out,_,_ = self.history(.09)
        self.assertEqual(fit.push(p,gate,out)['status'],'unsupported_exposure')
        gate,fit,p,out,_,_ = self.history()
        out['split_s'] += .2
        self.assertEqual(fit.push(p,gate,out)['status'],'different_history')
