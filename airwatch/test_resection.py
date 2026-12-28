import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from optics import Lens,axes,lens_from_record
from .resection import calibration,main,read_survey,solve,FIELDS
from .resection_trials import estimate,landmarks,summarize


class Resection(unittest.TestCase):
    def setUp(self):
        self.camera=Lens(None,dict(size=[1280,720],principal_px=[638.,361.],
                                  projection=1,fit=1,k=[0.]*4,fov=8.))
        self.camera.R=axes(77.,-1.,2.)
        self.camera.eye=np.array([350.,164.,18.])
        self.a=lens_from_record(calibration(self.camera),0,True)
        self.a.eye-=np.array([0.,30.,0.])
        self.axis=np.array([1.,0.,0.])
        self.xyz,self.uv,self.fit=landmarks(self.camera,884,'spread')

    def exact(self):
        exact,ok=self.camera.project(self.xyz)
        self.assertTrue(ok.all())
        return exact

    def test_joint_recovery(self):
        start=lens_from_record(calibration(self.camera),0,True)
        start.R=axes(77.2,-1.2,1.7)
        start.eye+=np.array([1.,-1.,.5])
        result=solve(start,self.xyz,self.exact(),self.fit,move=True)
        self.assertEqual(result.status,'accepted')
        self.assertLess(result.check_rmse,.001)
        self.assertLess(abs(result.lens.f-self.camera.f),.01)
        np.testing.assert_allclose(result.lens.R,self.camera.R,atol=1.e-6)
        np.testing.assert_allclose(result.lens.eye,self.camera.eye,atol=.001)
        np.testing.assert_allclose(start.eye,self.camera.eye+[1.,-1.,.5])
        self.assertEqual(calibration(result.lens)['cameras']['cam0']['cx'],638.)

    def test_mislabeled(self):
        for mode in ('surveyed','free'):
            lens,status,_=estimate(self.a,self.camera,self.axis,838,'mislabel',mode)
            self.assertEqual(status,'accepted')
            self.assertLess(abs(lens.f/self.camera.f-1.),.01)

    def test_fit_does_not_see_checks(self):
        solve_here=lambda:solve(self.camera,self.xyz,self.uv,self.fit,move=True)
        before=solve_here()
        self.uv[~self.fit]+=.2
        after=solve_here()
        self.assertEqual(before.status,'accepted')
        self.assertNotEqual(before.check_rmse,after.check_rmse)
        self.assertEqual(calibration(before.lens),calibration(after.lens))
        self.uv[-1,0]+=6.
        rejection=solve_here()
        self.assertEqual(rejection.status,'check')
        self.assertIsNone(rejection.lens)

    def test_reject(self):
        for case,status in [('strip','cluster'),('single_depth','depth'),('independent','check')]:
            lens,out,_=estimate(self.a,self.camera,self.axis,838,case,'free')
            self.assertEqual(out,status)
            self.assertIsNone(lens)
        self.assertEqual(solve(self.camera,self.xyz,self.uv,~np.zeros(36,bool)).status,'sparse')

    def test_common_bias_can_pass(self):
        lens,status,_=estimate(self.a,self.camera,self.axis,838,'biased','surveyed')
        self.assertEqual(status,'accepted')
        self.assertGreater(np.linalg.norm(lens.R[0]-self.camera.R[0]),.0003)

    def test_invalid_points(self):
        for bad in (self.fit.astype(float),self.fit[:-1]):
            with self.assertRaises(ValueError):
                solve(self.camera,self.xyz,self.uv,bad)
        self.uv[1]=self.uv[0]
        with self.assertRaises(ValueError):
            solve(self.camera,self.xyz,self.uv,self.fit)
        with self.assertRaises(ValueError):
            read_survey([{'id':'repeat','split':'fit'}]*2)

    def test_accounting(self):
        result=summarize([('check',2.,3,[]),('accepted',.5,2,[None,(22.,22.,0.,1.,3.)])])
        self.assertEqual([result[k] for k in
                          ['scheduled','scored','lost','withheld','outside20']],[5,1,1,3,1])

    def test_command(self):
        with TemporaryDirectory() as td:
            a,b,c=[Path(td)/name for name in ('rough.json','survey.csv','fitted.json')]
            a.write_text(json.dumps(calibration(self.camera)))
            def invoke():
                rows=[','.join(FIELDS)]
                for i,(p,q,fit) in enumerate(zip(self.xyz,self.uv,self.fit)):
                    rows.append(','.join(map(str,[i,'fit' if fit else 'check',*p,*q])))
                b.write_text('\n'.join(rows))
                with patch('sys.argv',['resection',str(a),str(b),str(c),'--move']):
                    main()
            self.uv[-1,0]+=8.
            with self.assertRaises(SystemExit) as e:
                invoke()
            self.assertEqual(e.exception.code,2)
            self.assertFalse(c.exists())
            self.uv[-1,0]-=8.
            invoke()
            self.assertIn('cameras',json.loads(c.read_text()))
            with self.assertRaises(FileExistsError):
                invoke()
