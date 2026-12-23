import unittest

import numpy as np
from sitegeo import enu,llh
from .check_displacement import verify
from .offset_case import shifted
from .geometry import unit
from .station_study import compare


class CaseTests(unittest.TestCase):
    def test_report_edit_preserves_pose(self):
        xyz = np.array([3000.,-600.,160.])
        lon,lat,h = llh(xyz)
        base = dict(t=10.,id='T',lon=lon,lat=lat,h=h,heading_deg=134.,pitch_deg=2.)
        delta = np.array([20.,-14.,10.])
        changed = shifted(base,delta)
        np.testing.assert_allclose(enu(changed['lon'],changed['lat'],changed['h']),xyz+delta,atol=1.e-6)
        self.assertEqual(base['h'],h)
        self.assertEqual(changed['pitch_deg'],base['pitch_deg'])

    def test_stations(self):
        xyz = np.array([0.,2000.,18.])
        a = np.zeros(3)
        for b in [np.array([.24,0.,0.]),np.array([250.,0.,0.])]:
            rays = [unit(xyz-a),unit(xyz-b)]
            offset = unit(xyz)*150.
            result = compare([a,b],rays,xyz+offset)
            if b[0]<1:
                self.assertIsNone(result)
            else:
                np.testing.assert_allclose(result['discrepancy'],offset,atol=1.e-6)

    def test_archived_sweeps(self):
        self.assertEqual(verify()[1:],(3840,1296,28800))
