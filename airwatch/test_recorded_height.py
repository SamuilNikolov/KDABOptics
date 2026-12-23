import unittest

import numpy as np

from .check_recorded_height import counts
from .height_recorded import CONTROLS,reports
from .recorded_height_report import aggregate,pair


class RecordedHeightTests(unittest.TestCase):
    def test_pairing_preserves_original_draw(self):
        t = np.arange(80)/5.
        position = np.column_stack((t*50.,t*4.,t+60.))
        right = np.tile([0.,1.,0.],(len(t),1))
        noise = np.ones_like(position)
        draw = t,t,position,position-10.,right[:,::-1],right,noise,t<0.
        for case,ctrl in CONTROLS.items():
            a = reports(draw,case,-1)
            b = reports(draw,ctrl,-1)
            delta = np.array(a.points['A'])-b.points['A']
            z = -25. if case=='up25' else -10.
            np.testing.assert_allclose(delta,(t>=7.)[:,None]*[0.,0.,z],atol=1.e-5)
        np.testing.assert_array_equal(noise,np.ones_like(noise))

    def test_unknown_control_never_earns_paired_credit(self):
        spec = dict(clip='WX_Heavy_landing_DA42',seed=0)
        base = dict(case='noisy',link='unknown',sign=0,duration=4.,arm='constant',
                    mode='constant',valid=True,status='bounded',estimate_m=0.,low_m=-5.,high_m=5.,expected_m=0.)
        shift = dict(base,case='up10',link='verified',estimate_m=10.,sign=1,low_m=6.,high_m=14.,expected_m=10.)
        rows = list(pair(spec,[base,shift]))
        row = dict(aggregate(rows[1:]),case='up10',arm='constant')
        self.assertEqual(counts(row,1)['signed'],1)
        self.assertEqual(row['paired'],0)
        with self.assertRaises(ValueError):
            counts(dict(row,paired=1),1)
        unknown = dict(aggregate([dict(rows[1],link='unknown')]),case='up10',arm='constant')
        self.assertEqual(counts(unknown,1)['confirmed'],0)
        self.assertEqual(unknown['raw'],1)
        self.assertEqual(unknown['error_m_n'],0)
