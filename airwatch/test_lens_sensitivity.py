from types import SimpleNamespace
from unittest import TestCase

import numpy as np

from optics import axes
from .lens_sensitivity import angle,CASES,fixed_support,rays,transitions


class LensSensitivityTests(TestCase):
    def setUp(self):
        self.camera = SimpleNamespace(R=axes(0,0),f=1000.,model=1,center=np.array([639.5,359.5]),
             w=1280,h=720,eye=np.zeros(3),spec=dict(principal_px=[639.5,359.5],projection=1,
             k=[0]*4,fit=1,fov=np.degrees(2*np.arctan(.64))))
        self.xy = self.camera.center+np.array([[0,0],[100,0],[0,100]])

    def test_center_and_roll(self):
        original = rays(self.xy,self.camera,'reference',0)
        for kind,x in CASES:
            result = rays(self.xy,self.camera,kind,x)
            np.testing.assert_allclose(np.linalg.norm(result,axis=1),1,atol=1e-12)
            if kind in ('focal_pct','roll_deg'):
                np.testing.assert_allclose(result[0],original[0])
            if kind=='pitch_deg':
                self.assertAlmostEqual(angle(result,original)[0],abs(x))
                self.assertAlmostEqual(result[0,2],np.sin(np.radians(x)))
        rotated = rays(self.xy,self.camera,'roll_deg',90)
        np.testing.assert_allclose(rotated[1],original[2],atol=1e-12)

    def test_shift_sign_and_scale(self):
        base = rays(self.xy,self.camera,'reference',0)
        left = rays(self.xy,self.camera,'cx_px',3)
        up = rays(self.xy,self.camera,'cy_px',3)
        self.assertLess(left[0,0],0)
        self.assertGreater(up[0,2],0)
        self.assertAlmostEqual(angle(base,left)[0],np.degrees(np.arctan(.003)))
        longer = rays(self.xy,self.camera,'focal_pct',1.)
        self.assertAlmostEqual(angle(base,longer)[1],np.degrees(np.arctan(.1)-np.arctan(100/1010)))

    def test_fixed_support(self):
        a = dict(spec={},rec=SimpleNamespace(scene=np.arange(3),lenses={0:self.camera}),
                 truth=np.eye(3),errors=np.array([1.,np.nan,3.]))
        b = dict(a,errors=np.array([2.,3.,np.nan]))
        np.testing.assert_array_equal(fixed_support([a,b]),[True,False,False])
        with self.assertRaisesRegex(ValueError,'different'):
            fixed_support([a,dict(b,spec={'normalized':True})])
        with self.assertRaisesRegex(ValueError,'no common'):
            fixed_support([a,dict(b,errors=np.full(3,np.nan))])

    def test_error_transitions_overlap_correct_changes(self):
        a,b = ['DA42','DA62','','DA42',''],['DA62','DA42','','DA42','DA42']
        self.assertEqual(transitions('DA42',a,b),dict(paired=5,both_correct=1,gained_correct=2,
                         lost_correct=1,both_wrong=0,new_wrong=1,removed_wrong=1,both_withheld=1))
        with self.assertRaises(ValueError):
            transitions('DA42',a,b[:2])

    def test_bad_camera(self):
        with self.assertRaises(ValueError):
            rays(self.xy,self.camera,'focal_pct',-100)
        with self.assertRaises(ValueError):
            rays(self.xy,self.camera,'invalid',1)
        self.camera.R = np.eye(3)
        with self.assertRaises(ValueError):
            rays(self.xy,self.camera,'reference',0)
