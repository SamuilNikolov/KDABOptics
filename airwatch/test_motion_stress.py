import unittest
from unittest.mock import patch

import numpy as np

from . import motion_stress as trial
from .motion_reverse import opposite


class StressTests(unittest.TestCase):
    def test_age_only_before(self):
        source = dict(pulse=np.array([2.,3.,4.]),point=np.zeros((3,3)),velocity=np.ones((3,3)))
        scene = [None,None,[dict(t=1.)]]
        record = ('step',2.5,source,{}, {})
        with patch.object(trial.pool.run.base,'parameters',return_value=(0.,0.,2.,.35)):
            case,_,updated,_,_ = opposite(scene,'check',1,record)
        self.assertEqual(case,'severe_clear')
        np.testing.assert_allclose(updated['point'][:,0],[-1,0,0])
        self.assertFalse(source['point'].any())
        with self.assertRaises(ValueError):
            opposite(scene,'check',1,('other',*record[1:]))

    def test_one_and_two_cuts(self):
        data = np.zeros((200,3,5,9))
        data[...,0,:] = [0,1,0,1,2,40,20,3,4.8]
        data[...,1,:] = [0,1,0,1,3,40,-40,3,4.8]
        data[0,0,1,6] = -80
        data[1,0,0,6] = 30
        self.assertEqual(trial.thresholds(data,0.,True),((.5,1.),2))
        self.assertEqual(trial.thresholds(data,0.,False),((1.,1.),1))

    def test_control_and_signs(self):
        data = np.zeros((2,3,4,9))
        data[:,1,0] = [0,1,0,1,3,40,30,2,5]
        data[:,2,0] = [0,1,0,1,6,40,-30,2,5]
        data[0,0,0] = data[0,1,0]
        sizes = np.full(2,30.)
        result = trial.evaluate(data,sizes,0.,(.5,.9))
        self.assertEqual(result[0,1].tolist(),[True,False,False,False])
        self.assertTrue(result[1,1].all())
        self.assertFalse(result[1,2].any())
        result = trial.evaluate(data,sizes,1.96,(.7,.5))
        self.assertFalse(result[1,1].any())
        self.assertEqual(result[1,2].tolist(),[True,True,True,False])

    def test_reference_case(self):
        data = np.zeros((2,3,4,9))
        data[:,2,0] = [3,1,0,1,5,40,-30,2,6]
        sizes = np.full(2,30.)
        check = trial.base.evaluate(data,sizes,'relaxed_contrast','repeat',.55)
        observed = trial.evaluate(data,sizes,0.,(.55,.55))
        np.testing.assert_array_equal(check[:,:,1:],observed)
