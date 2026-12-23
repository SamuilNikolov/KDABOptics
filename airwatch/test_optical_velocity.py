from unittest import TestCase
from unittest.mock import patch

import numpy as np

from .optical_velocity import WINDOWS,Velocity,optical_position


def sample(t,velocity=(30.,40.,-2.),track=1,label='DA42'):
    eye = np.array([10.,5.,1.])
    delta = np.array([800.,600.,30.])+np.asarray(velocity)*t
    distance = np.linalg.norm(delta)
    return dict(track=track,visual_model=label,model=label,eye_enu=eye,ray_enu=delta/distance,
                metric=dict(range_m=distance,enu_m=delta+eye,method='frontal_span'),status='conditional')


class VelocityTests(TestCase):
    def test_exact_speed_for_two_tracks_and_windows(self):
        engine = Velocity('span')
        for i in range(151):
            t = i/30
            result = engine.step(t,[sample(t),sample(t,(6.,8.,3.),2)])
            for w in WINDOWS:
                for track,speed,climb in ((1,50.,-2.),(2,10.,3.)):
                    row = result[track][w]
                    if t<.8*w-1.e-8:
                        self.assertEqual(row['status'],'warmup')
                    else:
                        self.assertEqual(row['status'],'accepted')
                        self.assertAlmostEqual(row['speed_mps'],speed)
                        self.assertAlmostEqual(row['climb_mps'],climb)
                        self.assertLessEqual(row['span_s'],w+1.e-8)
        self.assertLessEqual(len(engine.history[1]),136)

    def test_missing_frame_and_resets(self):
        engine = Velocity('span')
        for i in range(20):
            engine.step(i/10,[sample(i/10)])
        self.assertEqual(engine.step(2.,[sample(2.,label=None)])[1][1.5]['status'],'no_visual_pose')
        self.assertEqual(engine.step(2.1,[sample(2.1)])[1][1.5]['status'],'accepted')
        self.assertEqual(engine.step(2.2,[sample(2.2,label='DA62')])[1][1.5]['status'],'warmup')
        self.assertEqual(len(engine.history[1]),1)
        engine.step(2.3,[sample(2.3,label='DA62')])
        self.assertEqual(engine.step(2.6,[sample(2.6,label='DA62')])[1][1.5]['status'],'warmup')
        self.assertEqual(len(engine.history[1]),1)
        engine.step(3.,[])
        self.assertFalse(engine.history)

    def test_centerline_only_when_explicit(self):
        with patch('airwatch.optical_velocity.intersection',return_value=np.nan) as hit:
            optical_position(sample(0.),'span')
            hit.assert_not_called()
            engine = Velocity('assume_07R')
            data = engine.step(0.,[sample(0.)])
            self.assertEqual(data[1][1.5]['status'],'no_intersection')
            self.assertEqual(hit.call_args.args[-1],'07R')
            hit.return_value = 500.
            obs = sample(1.)
            pos,distance = optical_position(obs,'assume_07R')
            self.assertEqual(distance,500.)
            np.testing.assert_allclose(pos,obs['eye_enu']+500*obs['ray_enu'])

    def test_bad_geometry_clock_or_duplicate(self):
        engine = Velocity('span')
        engine.step(1.,[sample(1.)])
        with self.assertRaises(ValueError):
            engine.step(1.,[])
        with self.assertRaises(ValueError):
            engine.step(2.,[sample(2.),sample(2.)])
        for key,value in [('method','assumed_centerline_07R'),('range_m',-1.),('enu_m',[0.,1.,2.])]:
            obs = sample(0.)
            obs['metric'][key] = value
            with self.assertRaises(ValueError):
                optical_position(obs,'span')

    def test_outliers_abstain_and_future_frames_do_not_change_earlier_results(self):
        engine = Velocity('span')
        for i in range(20):
            result = engine.step(i/10,[sample(i/10,(150.,0.,0.))])
        self.assertEqual(result[1][1.5]['status'],'implausible')
        old = result[1][1.5]['speed_mps']
        for i in range(20,40):
            t = i/10
            current = engine.step(t,[sample(t,(15.+(-1)**i*12.,0.,0.))])
        self.assertEqual(current[1][1.5]['status'],'scatter')
        self.assertEqual(old,result[1][1.5]['speed_mps'])
