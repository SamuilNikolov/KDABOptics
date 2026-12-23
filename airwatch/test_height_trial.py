from itertools import product
import unittest

import numpy as np

from .height_campaign import validate
from .height_trial import ARMS,CASES,DURATIONS,ORIGINAL,SIGMAS,evaluate,select


class HeightTrialTests(unittest.TestCase):
    def test_penalized_choice(self):
        fits = {k:dict(loss=20.,scatter=1.) for k in ARMS}
        self.assertEqual(select(fits),'constant')
        fits['horizontal']['loss'] = 4.
        self.assertEqual(select(fits),'horizontal')
        fits['lateral']['loss'] = 6.
        self.assertEqual(select(fits),'lateral')
        fits['linear']['loss'] = 0.
        self.assertEqual(select(fits),'lateral')

    def test_drift_selection_and_receipt_validation(self):
        t = np.arange(151)/5.-15.
        base = np.column_stack([45.*t,1800.+1.2*t*t,220.+t])
        rays = base/np.linalg.norm(base,axis=1)[:,None]
        rates = np.gradient(rays,t,axis=0)
        # East drift here resembles angular drift. The less costly lateral
        # approximation wins and biases height despite covering the target.
        east = base+[0.,0.,10.]+t[:,None]*[2.,0.,0.]
        approximation = list(evaluate(t,rays,rates,east,.5))[-1]
        self.assertEqual(approximation['mode'],'lateral')
        self.assertLess(approximation['estimate_m'],8.)
        self.assertGreater(approximation['high_m'],10.)
        reports = base+[0.,0.,10.]+t[:,None]*[0.,2.,0.]
        fits = list(evaluate(t,rays,rates,reports,.5))
        self.assertEqual(fits[-1]['mode'],'horizontal')
        self.assertAlmostEqual(fits[-1]['estimate_m'],10.)
        rows = []
        for c,s,d in product(CASES,SIGMAS,DURATIONS):
            target = None if c=='radial150' else (10. if c.startswith('up') else 0.)
            for r in fits:
                rows.append(dict(case=c,sigma=s,duration=d,expected_m=target,
                                 vector=False if c in ORIGINAL else None,**r))
        validate(dict(seed=0),rows)
        rows[-1]['estimate_m'] += .01
        with self.assertRaises(ValueError):
            validate(dict(seed=0),rows)
