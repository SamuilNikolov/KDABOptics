from copy import deepcopy
import unittest

from .block_camera import CASES,METHODS,validate
from .stress_noise import transform
import numpy as np


def silent():
    return {c:dict(ready=25,eligible=12,methods={m:dict(early=False,first=None)
                 for m in METHODS}) for c in CASES}


def event(t=1.3,source='contrast'):
    return dict(time=t,source=source,quality='verified',error=1.,aligned=True,
                exact=True if source=='contrast' else None)


class CameraTests(unittest.TestCase):
    def test_earliest_and_ties(self):
        r = silent()
        rows = r['side25']['methods']
        for a in rows.values():
            a['first'] = event(1.6,'level')
        rows['robust45']['first'] = event()
        validate(None,r)
        rows['robust5']['first'] = event(1.1)
        with self.assertRaises(ValueError):
            validate(None,r)
        rows['robust5']['first'] = event(1.6)
        with self.assertRaises(ValueError):
            validate(None,r)

    def test_missing_support_and_early_change(self):
        r = silent()
        r['side25']['methods']['robust45']['first'] = event()
        validate(None,r)
        bad = deepcopy(r)
        bad['side25']['eligible'] = 0
        with self.assertRaises(ValueError):
            validate(None,bad)
        r['side15']['methods']['angle60']['early'] = True
        with self.assertRaises(ValueError):
            validate(None,r)

    def test_fast_measurement_retains_initial_error(self):
        rng = np.random.default_rng(4)
        a = rng.normal(size=(45,3))
        t = np.arange(len(a))*.2
        for rho in (.4,.65,.975):
            x = transform(a,t,rho)
            np.testing.assert_array_equal(x[0],a[0])
            np.testing.assert_allclose((x[1:]-rho*x[:-1])/np.sqrt(1.-rho**2),
                                       (a[1:]-.9*a[:-1])/np.sqrt(1.-.9**2))
