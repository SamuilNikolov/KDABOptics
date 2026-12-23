import unittest

import numpy as np

from optics import axes
from .fixed_views import pinhole
from .mount_audit import MovingProjection
from .mount_motion import virtual,BORDER
from .row_readout import Scan
from .row_audit import ScannedProjection


class ReadoutAuditTests(unittest.TestCase):
    def setUp(self):
        self.source = pinhole(1920,1080,7.,[.45,18.,3.],axes(223,-1.4))
        self.lens = virtual(self.source)
        self.frames = [dict(t=t,shift=s,accepted=True,confidence=1.)
                       for t,s in [(11.,[0,0]),(11.12,[-5,2]),(12.14,[1,-7])]]

    def test_global_shutter_parity(self):
        camera = ScannedProjection(self.lens,self.frames,0)
        old = MovingProjection(self.lens,'flow',self.frames)
        np.testing.assert_allclose(camera.residuals(),old.residuals(),atol=1.e-8)
        points = self.source.eye+1000*np.stack([self.source.R[0]]*3)
        np.testing.assert_array_equal(camera.project(points)[0],old.project(points)[0])

    def test_inverse_scan_rays(self):
        target = np.array([[14,23],[40,690],[900,250],[1235,680],[1284,430]])
        for ms in (8,24):
            camera = ScannedProjection(self.lens,self.frames,ms)
            scan = Scan(self.source,self.lens,ms)
            world = []
            for r in self.frames:
                x,y = scan.mapping(r['t']-11.)
                cols,rows = (target+BORDER+r['shift']).T
                lookup = np.column_stack([x[rows,cols],y[rows,cols]])
                directions,ok = self.source.rays(lookup)
                self.assertTrue(ok.all())
                world.append(self.source.eye+directions*2300)
            world = np.array(world)
            pixels,visible = camera.project(world)
            np.testing.assert_allclose(pixels,np.stack([target]*3),rtol=0,atol=.0006)
            self.assertTrue(visible[:,:4].all())
            self.assertFalse(visible[:,4].any())
            np.testing.assert_allclose(camera.project(world[:,0])[0],pixels[:,0],rtol=0,atol=1.e-6)

    def test_fail_invalid_clock(self):
        with self.assertRaisesRegex(ValueError,'clock'):
            ScannedProjection(self.lens,self.frames[:1]*2,8)
