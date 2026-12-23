import unittest

import numpy as np

from optics import axes
from .fixed_views import pinhole
from .mount_motion import virtual
from .row_flow import warp
from .row_flow_audit import CorrectedProjection,MS
from .row_audit import ScannedProjection
from .row_readout import Scan


class CorrectedProjectionTests(unittest.TestCase):
    def setUp(self):
        self.source = pinhole(1920,1080,6.,[.45,18.,3.],axes(223,-1.4))
        self.lens = virtual(self.source)
        self.frames = [dict(t=t,shift=s,slope=d,accepted=True,confidence=1.)
                       for t,s,d in [(11.,[0,0],[0,0]),(11.12,[-5,2],[-6,4]),(12.14,[1,-7],[3,-5])]]

    def test_sensor_points_inverse_after_warp(self):
        target = np.array([[.3,24],[23,704],[914,232],[1279,700],[1290,500]])
        camera = CorrectedProjection(self.lens,self.frames)
        scan = Scan(self.source,self.lens,MS)
        world = []
        for f in self.frames:
            x,y = scan.mapping(f['t']-11.)
            mapping = warp(f['shift'],f['slope'])
            uv = np.column_stack([target,np.ones(len(target))])@mapping.T
            ix,iy = np.floor(uv).astype(int).T
            fx,fy = (uv-np.floor(uv)).T
            def lookup(m):
                return ((1-fx)*((1-fy)*m[iy,ix]+fy*m[iy+1,ix])
                        +fx*((1-fy)*m[iy,ix+1]+fy*m[iy+1,ix+1]))
            rays,ok = self.source.rays(np.column_stack([lookup(x),lookup(y)]))
            self.assertTrue(ok.all())
            world.append(self.source.eye+rays*800)
        p,v = camera.project(world)
        np.testing.assert_allclose(p,np.stack([target]*3),atol=.0006,rtol=0)
        self.assertTrue(v[:,:4].all())
        self.assertFalse(v[:,4].any())
        np.testing.assert_allclose(camera.project(np.array(world)[:,3])[0],p[:,3],atol=.0006,rtol=0)

    def test_zero_slope_parity(self):
        base = ScannedProjection(self.lens,self.frames,MS)
        flat = CorrectedProjection(self.lens,[dict(f,slope=[0,0]) for f in self.frames])
        np.testing.assert_allclose(flat.residuals(),base.residuals())
        with self.assertRaises(ValueError):
            CorrectedProjection(self.lens,[dict(f,slope=[20,45]) for f in self.frames])
