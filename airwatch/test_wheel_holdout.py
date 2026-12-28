import unittest
import numpy as np

from .gear_trials import camera
from .wheel_bundle import fit
from .wheel_holdout import error_px, experiment, predict


class WheelForecast(unittest.TestCase):
    def setUp(self):
        self.t=np.arange(-10.,11.)
        self.x=1600.-68.*self.t
        self.scale=28000.*(1.+.004*self.t)
        self.px=camera(self.x,240.,0.,np.deg2rad(.4),self.scale)+50.*np.cos(self.t)
        self.args=self.t[:14],self.px[:,:14],self.t[14:],240.

    def test_known_later_calibration(self):
        for method,focal in [('anchor',28000.*(1.+.004*22.)),('logged',self.scale)]:
            model,pred=predict(*self.args,focal,22.,method)
            self.assertAlmostEqual(model.speed_mps,68.,places=4)
            self.assertLess(error_px(pred,self.px[:,14:]),1.e-5)
            self.assertAlmostEqual(model.range_at(10.),920.,places=4)

    def test_zero_drift(self):
        marks=camera(self.x,240.,0.,0.,28000.)
        for mode in ('yaw','drift','anchor','self'):
            model,pred=predict(self.t[:14],marks[:,:14],self.t[14:],240.,28000.,22.,mode)
            self.assertLess(error_px(pred,marks[:,14:]),1.e-5)
            self.assertFalse(model.boundary)

    def test_invalid(self):
        for mode,f,ref in [('free',28000.,22.),('logged',self.scale[:14],22.),
                           ('anchor',28000.,4.),('anchor',28000.,np.nan)]:
            with self.assertRaises(ValueError):
                predict(*self.args,f,ref,mode)
        with self.assertRaises(ValueError):
            predict(self.t[:14],self.px[:,:14],self.t[13:],240.,28000.,22.,'yaw')
        with self.assertRaises(ValueError):
            fit(self.t,self.px,240.,28000.,'self',focal_time=0.)

    def test_matched_samples(self):
        rows=list(experiment(2))
        self.assertEqual(len(rows),25)
        self.assertTrue(all(r['solved']==2 for r in rows))
        by_mode={(r['case'],r['method']):r for r in rows}
        for k in ('median_speed_kt','median_end_m','median_future_px'):
            self.assertEqual(by_mode['steady','logged'][k],by_mode['steady','yaw'][k])
            self.assertEqual(by_mode['linear','logged'][k],by_mode['stop','logged'][k])
