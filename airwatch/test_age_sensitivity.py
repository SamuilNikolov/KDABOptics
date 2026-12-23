from copy import deepcopy
import unittest

import numpy as np

from .age_sensitivity import band,reinterpret
from .receiver import Receiver
from .test_change_stream import changed
from .test_receiver import values


class AgeSensitivityTests(unittest.TestCase):
    def test_signed_interval(self):
        x,v = [-5.,4.],[50.,0.]
        a = band(x,v,0,200)
        self.assertEqual(a['endpoints_right_up_m'],[[-5.,4.],[5.,4.]])
        np.testing.assert_allclose(a['magnitude_m'],[4.,np.sqrt(41.)])
        b = band(x,v,-200,-100)
        np.testing.assert_allclose(b['magnitude_m'],[np.sqrt(116.),np.sqrt(241.)])
        self.assertEqual(band(x,v,100,100)['magnitude_m'],[4.,4.])
        self.assertEqual(band([0.,3.],[0.,0.])['magnitude_m'],[3.,3.])

    def test_invalid(self):
        for a,b in [(-301,300),(1,0),(0,True),(0,np.nan)]:
            with self.assertRaises(ValueError):
                band([5.,2.],[9.,3.],a,b)
        with self.assertRaises(ValueError):
            reinterpret(dict(status='level_unchanged'),0,50)

    def test_dynamic_information_preserves_record(self):
        events = changed()
        rows = values(Receiver('A',motion_fit=True).run(events),'reports')
        step = next(r['motion_fit'] for r in rows if 'motion_fit' in r)
        saved = deepcopy(step)
        self.assertEqual(step['age_sensitivity']['timing_only'],reinterpret(step,-250,250))
        v = np.array(step['age_sensitivity']['apparent_right_up_mps'])
        alt = reinterpret(step,150,200)
        for lag,endpoint in zip((.15,.20),alt['endpoints_right_up_m']):
            np.testing.assert_allclose(endpoint,np.array(step['right_up_m'])+lag*v)
        self.assertEqual(saved,step)
