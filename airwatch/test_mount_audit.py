from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import numpy as np

from optics import axes
from .fixed_views import pinhole
from .mount_motion import rotated,transform,residual,virtual,MODES
from .mount_audit import MovingProjection,audit,diagnostics,statistics
from . import fixed_audit
from .test_fixed_audit import example


class MountAuditTests(TestCase):
    def setUp(self):
        self.src = pinhole(1920,1080,6.5,[1.,2.,12.],axes(228.4,-.58))
        self.lens = virtual(self.src)
        self.frames = [dict(t=t,accepted=True,shift=offset,confidence=.7,
                            synth_ms=7.,filter_ms=3.,compute_ms=30.)
                       for t,offset in [(1.,[0.,0.]),(1.05,[-7.,2.]),(1.8,[4.,-6.])]]

    def test_centers_hulls_and_motion_diagnostics(self):
        camera = MovingProjection(self.lens,'flow',self.frames)
        rays,_ = self.lens.rays([[0.,0.],[610.,325.],[1279.,719.]])
        world = np.tile(self.src.eye+1000*rays,(3,1,1))
        pixels,visible = camera.project(world)
        anchors,good = camera.project(world[:,1])
        np.testing.assert_allclose(anchors,pixels[:,1])
        np.testing.assert_array_equal(good,visible[:,1])
        self.assertTrue(good.all())
        metrics = camera.residuals()
        for i,f in enumerate(self.frames):
            elapsed = f['t']-1
            expected = rotated(self.lens,elapsed).project(world[i])[0]-f['shift']
            inside = ((expected>=-.5)&(expected<[1279.5,719.5])).all(axis=1)
            np.testing.assert_allclose(pixels[i],expected,rtol=0,atol=1.e-7)
            np.testing.assert_array_equal(visible[i],inside)
            H = transform(self.src,self.lens,elapsed)
            np.testing.assert_allclose(metrics[i],residual(self.src,self.lens,H,f['shift']),atol=1.e-7)
        _,valid = camera.project(np.tile(self.lens.eye-self.lens.R[0],(3,1)))
        self.assertFalse(valid.any())
        with self.assertRaises(ValueError):
            camera.project(world[:2])

    def test_static_reference_and_timing_budgets(self):
        for r in self.frames:
            r.update(shift=[0.,0.],confidence=None)
        self.frames[1]['compute_ms'] = 31.
        camera = MovingProjection(self.lens,'steady',self.frames)
        np.testing.assert_allclose(camera.residuals(),0.,atol=1.e-8)
        costs = statistics(diagnostics(camera,self.frames))
        self.assertEqual((costs['over_budget'],costs['total_ms50'],costs['synth_ms50']),(1,33.,7.))
        self.frames[1]['synth_ms'] = -1
        with self.assertRaises(ValueError):
            diagnostics(camera,self.frames)

    def test_invalid_shifts_or_missing_acceptance(self):
        with self.assertRaises(ValueError):
            MovingProjection(self.lens,'moving',self.frames)
        for change in (dict(accepted=False),dict(shift=[16.,0.]),dict(confidence=float('nan'))):
            frames = deepcopy(self.frames)
            frames[1].update(change)
            with self.assertRaises(ValueError):
                MovingProjection(self.lens,'phase',frames)
        with TemporaryDirectory() as tmp,self.assertRaises(ValueError):
            audit(Path(tmp))

    def test_four_way_match_uses_steady_as_baseline(self):
        key,group = example()
        values = dict(zip(MODES,[group[k] for k in ('resize','fixed','center','resize')]))
        report = fixed_audit.audit([(key,values)],modes=MODES)
        rows = {r['mode']:r for r in report['paired'] if r['role']=='target'}
        self.assertEqual(rows['moving']['lost'],1)
        self.assertEqual(rows['flow']['lost'],0)
        self.assertEqual(set(r['paired'] for r in rows.values()),{1})
        with self.assertRaises(ValueError):
            fixed_audit.audit([(key,values)],modes=MODES+('flow',))
