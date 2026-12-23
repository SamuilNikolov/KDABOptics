from copy import deepcopy
import unittest

import numpy as np

from .change_recorded import ONSET,evaluate,observe,prior
from .change_recorded_report import pair,summarize
from .check_change_recorded import cell


def example(case,profile='continuous'):
    frames = [dict(t=j/30.,observations=[
        dict(track=1,eye_enu=[0.,0.,0.],ray_enu=[0.,1.,0.])]) for j in range(480)]
    clip = dict(actor='A',optical=frames,targets=[['A'] for f in frames])
    t = np.arange(80)/5.
    q = np.tile([0.,1000.,0.],(80,1))
    pos = q+t[:,None]*[0.,35.,0.]
    rays = q/1000.
    right = np.tile([1.,0.,0.],(80,1))
    state = t,t,pos,pos-7.*rays,rays,right,np.zeros_like(q),None
    feed,delta = prior.reports(state,case,1)
    masked = prior.optical(frames,profile)
    return clip,masked,case,state,delta,list(observe(masked,feed))


class RecordedTests(unittest.TestCase):
    def test_first_response_and_followup(self):
        rows = list(evaluate(*example('side25')))
        base = list(evaluate(*example('noisy')))
        results = [r for r in pair(base+rows) if r['case']=='side25' and r['method']=='change5']
        a, = results
        self.assertTrue(a['signed'])
        first = a['first']
        self.assertAlmostEqual(first['t'],.4)
        self.assertTrue(first['fit']['exact'])
        self.assertLess(first['fit']['jump_error'],1.e-4)
        self.assertLess(first['fit']['optical_error'],1.e-4)
        self.assertGreater(first['fit']['mean_error'],15.)
        self.assertLess(first['follow']['error'],1.e-4)
        panel = dict(method='change5',case='side25',**summarize(results))
        cell(panel,1)
        with self.assertRaises(ValueError):
            cell(dict(panel,exact=2),1)

    def test_missing_target_labels_cannot_change_fit_or_time(self):
        args = example('side25')
        before = list(evaluate(*args))
        clip = deepcopy(args[0])
        # This intervening camera frame is never sampled directly by a packet.
        clip['targets'][int(ONSET*30)+1] = ['B']
        after = list(evaluate(clip,*args[1:]))
        compared = 0
        for a,b in zip(before,after,strict=True):
            if a['first']:
                self.assertEqual(a['first']['t'],b['first']['t'])
                self.assertEqual(a['first']['fit'],b['first']['fit'])
                self.assertEqual(b['first']['bridge'],'wrong')
                compared += 1
        self.assertGreater(compared,1)

    def test_no_alert_on_empty_association_or_exact_radial_station(self):
        for case,profile in [('side100','cold'),('radial150','continuous')]:
            got = list(evaluate(*example(case,profile)))
            self.assertFalse(any(a['first'] for a in got))
            self.assertEqual(got[0]['verified'],0 if profile=='cold' else 45)
