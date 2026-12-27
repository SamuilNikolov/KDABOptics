import json
import unittest

import numpy as np

from . import blind_direction as m
from . import blind_direction_results as result
from .test_blind_band import unpack
from .test_rebound import track


class DirectionTests(unittest.TestCase):
    def test_eligibility_and_reference(self):
        q = unpack(track(75.,0.))
        weights = m.sources()
        spec = m.validate(json.loads(m.MODEL.read_text()))
        baseline = json.loads(m.band.base.MODEL.read_text())
        original = next(d for k,d,_ in m.band.base.limits(q['base'],baseline,0) if k=='fit_pair')
        seen = set()
        for mode,k,d,part in m.estimates(q,spec,weights):
            seen.add((mode,k))
            self.assertTrue((d[~q['active']]==0.).all())
            self.assertTrue((np.sign(d)*part[0]>=abs(d)-1.e-6).all())
            if (mode,k)==('original','fit_pair'):
                np.testing.assert_allclose(d,original)
        self.assertEqual(len(seen),len(m.MODES)*len(m.METHODS))

    def test_guard_uses_latest_ray(self):
        q = unpack(track(90.,0.))
        q['ray'][-1] = 1.
        records = {k:part for k,part,_ in m.proposals(q,m.sources())}
        for key in ('network_guard','ray_guard'):
            self.assertLessEqual(abs(records[key][0][-1]),1.)

    def test_malformed_challenge(self):
        spec = json.loads(m.MODEL.read_text())
        spec['cuts']['changing']['tail'] = np.nan
        with self.assertRaises(ValueError):
            m.validate(spec)

    def test_windows_do_not_cross_histories(self):
        cases = m.changing.CASES
        masks = dict(result.selections('dynamic',np.full(18,30.)))
        self.assertEqual(len(set(cases)),9)
        for name in m.changing.SHAPES:
            np.testing.assert_equal(masks[name],[s==name for s,_ in cases]*2)
        with self.assertRaises(ValueError):
            m.changing.design('test',852000,m.changing.clips('test')[0])
