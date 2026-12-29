import unittest
import numpy as np

from .vector_errors import FIELDS, common, errors
from .vector_yield import measure


class VectorTests(unittest.TestCase):
    def test_direction_and_magnitude(self):
        axis=np.array([0.,1.,0.])
        true=np.array([[[1.,1.,1.],[0.,12.,0.]]])
        pred=np.array([[[4.,5.,13.],[12.,0.,5.]]])
        values=dict(zip(FIELDS,errors(pred,true,axis)[0],strict=True))
        self.assertEqual(values['position_m'],13.)
        self.assertEqual(values['along_m'],4.)
        self.assertEqual(values['cross_m'],3.)
        self.assertEqual(values['ground_speed_mps'],0.)
        self.assertEqual(values['speed3_mps'],1.)
        self.assertEqual(values['climb_mps'],5.)
        self.assertEqual(values['track_deg'],90.)
        self.assertAlmostEqual(values['slope_deg'],22.619865,places=5)

    def test_wraparound_and_low_speed(self):
        axis=np.array([1.,0.,0.])
        a=np.zeros((3,2,3))
        a[:,1,1]=[20.,7.,20.]
        a[:,1,0]=-1.
        b=a.copy()
        b[:,1,0]=1.
        b[2]=np.nan
        x=errors(b,a,axis)
        self.assertAlmostEqual(x[0,-2],5.72481,places=5)
        pos,angle=common(np.stack((x,errors(a,a,axis))))
        self.assertEqual(pos.tolist(),[True,True,False])
        self.assertEqual(angle.tolist(),[True,False,False])
        b[2,0,0]=0.
        with self.assertRaises(ValueError):
            errors(b,a,axis)

    def test_yield(self):
        absent=dict(status='no_track',position_m=None)
        good=dict(status='supported',position_m=20.,vertical_m=1.,ground_speed_mps=-2.,
                  climb_mps=-1.,track_deg=.5,ve=0.,vn=20.)
        scores=measure([absent,good],359.)
        self.assertEqual((scores['scheduled'],scores['under_20m'],scores['at_least_20m']),(2,0,1))
        self.assertEqual(scores['constant_mae_deg'],1.)
        self.assertEqual(scores['ground_speed_mae_mps'],2.)
        self.assertIsNone(measure([absent],0.)['mean_position_m'])
