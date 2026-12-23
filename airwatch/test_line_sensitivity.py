from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from optics import axes
from . import line_sensitivity as line
from .test_optical_velocity import sample


class SensitivityTests(TestCase):
    def test_rotation_signs_and_magnitude(self):
        basis = axes(227.,-2.)
        for variable,value,desired in [('yaw_deg',.1,axes(227.1,-2.)[0]),
                                        ('pitch_deg',-.05,axes(227.,-2.05)[0])]:
            rotation,offset = line.calibration(basis[1],variable,value)
            np.testing.assert_allclose(rotation@basis[0],desired,atol=1.e-10)
            np.testing.assert_allclose(rotation.T@rotation,np.eye(3),atol=1.e-10)
            self.assertAlmostEqual(np.linalg.det(rotation),1.)
            np.testing.assert_array_equal(offset,np.zeros(3))
        for variable,v in [('nominal',5.),('foo',0.),('line_m',np.nan)]:
            with self.assertRaises(ValueError):
                line.calibration(basis[1],variable,v)

    def test_line_offset_matches_shifted_runway(self):
        start,axis,length = line.runways['07R']
        camera = start+np.array([-200.,400.,10.])
        rays = start+np.array([.25,.5,.75])[:,None]*length*axis-camera
        rays /= np.linalg.norm(rays,axis=1,keepdims=True)
        values = dict(zip(line.CASES,line.geometry(camera,rays,axes(0)[1])))
        for signed in (-10.,0.,10.):
            key = ('line_m',signed) if signed else ('nominal',0.)
            location,d = values[key]
            self.assertTrue(np.isfinite(d).all())
            np.testing.assert_allclose((location-start)[:,:2]@[-axis[1],axis[0]],signed,atol=1.e-7)
            np.testing.assert_allclose(location,camera+d[:,None]*rays)

    def test_no_future_leak_and_matches_velocity_control(self):
        lens = SimpleNamespace(eye=sample(0.)['eye_enu'],R=axes(0.))
        frames = [dict(frame=i,t=i/10,observations=[sample(i/10)]) for i in range(25)]
        with patch.dict(line.runways,{'07R':(np.array([360.,5.,0.]),np.array([.6,.8,0.]),1500.)}):
            data = dict(line.infer(lens,frames))
            first = dict(line.infer(lens,frames[:18]))
            standard = line.velocity.Velocity('assume_07R')
            for row in frames:
                fit = standard.step(row['t'],row['observations'])[1][1.5]
                info = data['nominal',0.][row['frame'],1][1]
                self.assertEqual(fit['status'],info['status'])
                if fit['status']=='accepted':
                    self.assertAlmostEqual(info['speed_mps'],fit['speed_mps'])
            self.assertEqual(fit['status'],'accepted')
            for key,values in first.items():
                for k,(pos,estimate) in values.items():
                    np.testing.assert_allclose(data[key][k][0],pos)
                    self.assertEqual(data[key][k][1]['status'],estimate['status'])
                    if 'speed_mps' in estimate:
                        self.assertAlmostEqual(data[key][k][1]['speed_mps'],estimate['speed_mps'])

    def test_paired_requires_availability_across_all_perturbations(self):
        cases = {k:({0:[3.,-1.],1:[3.,-1.]},{1:[1.,2.]}) for k in line.CASES}
        cases['pitch_deg',.1] = ({0:[3.,-1.]},{})
        clip = (('DA62','landing','blue'),(None,'DA62',None),[{},{}])
        with patch.object(line,'score',return_value=cases):
            data = line.compare([clip])
        for r in data['position']:
            if r['cohort']=='paired':
                self.assertEqual((r['exposures'],r['n'],r['vertical_m_bias']),(2,1,-1.))
        for r in data['velocity']:
            if r['cohort']=='paired':
                self.assertEqual((r['exposures'],r['n'],r['climb_mps_abs95']),(1,0,None))

    def test_empty_observations_and_clock_failures(self):
        lens = SimpleNamespace(eye=np.zeros(3),R=axes(0))
        row = dict(t=0.,frame=0,observations=[])
        self.assertTrue(all(not values for _,values in line.infer(lens,[row])))
        with self.assertRaises(ValueError):
            list(line.infer(lens,[row,row]))
        with self.assertRaises(ValueError):
            line.compare([])
