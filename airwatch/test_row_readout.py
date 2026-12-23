import unittest

import numpy as np

from optics import axes
from .fixed_views import pinhole,map_points
from .mount_motion import virtual,transform,rotated,SENSOR
from .row_readout import Scan,orientation,offsets


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.source = pinhole(1920,1080,6.,[.4,12.,3.],axes(227,-.65))
        self.lens = virtual(self.source)

    def test_midpoint_rotation(self):
        for t in (0.,.01,1.,2.44):
            np.testing.assert_allclose(orientation(t)@self.lens.R,rotated(self.lens,t).R,atol=1e-12)
        np.testing.assert_allclose(offsets([0,375.5,751],24),[-.012,0.,.012])
        with self.assertRaises(ValueError):
            offsets(1,34)

    def test_each_row_matches_independent_pinhole(self):
        for ms in (0,8,24):
            sensor = Scan(self.source,self.lens,ms)
            x,y = sensor.mapping(.75)
            for row in (0,47,370,685,SENSOR[1]-1):
                H = transform(self.source,self.lens,.75+offsets(row,ms))
                cols = [0,340,855,SENSOR[0]-1]
                expected = map_points(H,[(col,row) for col in cols])
                actual = np.column_stack([x[row,cols],y[row,cols]])
                np.testing.assert_allclose(expected,actual,atol=.00045,rtol=0)
            with self.assertRaises(ValueError):
                sensor.mapping(-1)
