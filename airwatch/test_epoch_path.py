import unittest

import numpy as np

from .epoch_path import lookup,project


class OpticalEpochTests(unittest.TestCase):
    def setUp(self):
        self.t=np.arange(10.)*.1
        self.axis=np.array([1.,0.,0.])
        self.finish=self.t+.02
        self.states=np.zeros((len(self.t),2,3))
        self.states[:,0,0]=self.t*50.
        self.states[:,0,2]=3.*self.t
        self.states[:,1]=[50.,0.,3.]

    def run_case(self,r=.8,age=.4,w=.11):
        return lookup(self.t,[r],[age],[w],self.finish,self.states,self.axis)

    def test_constant_motion(self):
        path=self.run_case()
        line=project(self.t,np.array([.8]),np.array([.4]),np.array([.11]),np.array([8]),
                     self.states,self.axis,np.array(['used']))
        np.testing.assert_allclose(line.state,path.state)
        np.testing.assert_allclose(line.bounds,path.bounds)
        np.testing.assert_allclose(path.bounds,[[14.5,25.5]])
        self.assertEqual((path.first[0],path.last[0]),(2,6))

    def test_interior_extremum(self):
        self.states[4,0,0]=100.
        np.testing.assert_allclose(self.run_case().bounds,[[14.5,100.]])
        self.states[3,0,0]=-50.
        np.testing.assert_allclose(self.run_case().bounds,[[-50.,100.]])

    def test_no_extrapolation(self):
        self.assertEqual(self.run_case(.1).status[0],'outside')
        self.assertEqual(self.run_case(age=.01).status[0],'not_ready')
        self.finish[5:]+=.5
        self.assertEqual(self.run_case().status[0],'not_ready')
        self.finish=self.t+.02
        self.states[4,1,0]=2.
        self.assertEqual(self.run_case().status[0],'path_slow')
        self.states[4]=np.nan
        v=self.run_case()
        self.assertEqual(v.status[0],'gap')
        self.assertTrue(np.isnan(v.bounds).all())

    def test_bad_completion_order(self):
        self.finish[1]=.8
        with self.assertRaises(ValueError):
            self.run_case()
