"""Analytic survey with a noncentered principal point and a tilted optical axis."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from optics import axes,lens_from_record
from .landmarks import FIELDS,load_points,main,solve


class LandmarkTests(unittest.TestCase):
    def setUp(self):
        self.eye = np.array([1436.2,405.3,17.1])
        self.basis = axes(254.2,-2.,6.)
        self.camera = (self.eye,1920,1080,12000.,(958.,538.))
        self.rows = []
        for i,(x,y) in enumerate([(160,150),(1730,120),(1400,850),(650,870),(730,430),(1280,720)]):
            p = self.eye+np.array([12000.,x-958.,538.-y])@self.basis*((1000+i*100)/12000)
            self.rows.append(dict(zip(FIELDS,[str(i),'fit' if i<4 else 'check',*p,x,y])))

    def test_rectified_roundtrip(self):
        calibration,report = solve(self.rows,*self.camera)
        lens = lens_from_record(calibration,0,True)
        np.testing.assert_allclose(lens.R,self.basis,atol=1e-10)
        np.testing.assert_allclose(lens.center,[958.,538.])
        self.assertAlmostEqual(np.linalg.det(lens.R),-1.)
        self.assertLess(report['check']['visible_rmse_px'],1e-6)
        self.assertLess(report['check']['angle_deg_max'],1e-7)

    def test_check_never_fits(self):
        before,_ = solve(self.rows,*self.camera)
        self.rows[-1]['x_px'] += 25
        after,report = solve(self.rows,*self.camera)
        self.assertEqual(after,before)
        self.assertAlmostEqual(report['check']['visible_rmse_px'],25/np.sqrt(2),places=5)
        np.testing.assert_allclose(report['landmarks'][-1]['predicted_minus_measured_px'],[-25.,0.],atol=1e-7)

    def test_behind_camera_is_counted(self):
        for k,eye in zip(FIELDS[2:5],self.eye):
            self.rows[-1][k] = 2*eye-self.rows[-1][k]
        _,report = solve(self.rows,*self.camera)
        self.assertEqual(report['check']['outside'],1)
        self.assertGreater(report['check']['angle_deg_max'],179.)
        self.assertIsNone(report['landmarks'][-1]['predicted_minus_measured_px'])

    def test_reject_bad_surveys(self):
        for rows in (self.rows[:4],self.rows[2:],self.rows+[self.rows[0]],
                     [dict(r,y_px=500) for r in self.rows]):
            with self.assertRaises(ValueError):
                solve(rows,*self.camera)
        for key,value in [('east_m',float('nan')),('x_px',1920),('split','test')]:
            with self.assertRaises(ValueError):
                solve(self.rows[:-1]+[{**self.rows[-1],key:value}],*self.camera)
        with self.assertRaises(ValueError):
            solve(self.rows,self.eye,1920,1080,1000)

    def test_cli_and_no_overwrite(self):
        with TemporaryDirectory() as tmp:
            path,out = Path(tmp)/'marks.csv',Path(tmp)/'survey'
            with path.open('w',newline='',encoding='utf8') as f:
                writer = csv.DictWriter(f,fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows(self.rows)
            argv = ['landmarks',str(path),str(out),'--eye',*map(str,self.eye),'--size','1920','1080',
                    '--principal','958','538','--focal-px','12000']
            with patch('sys.argv',argv):
                main()
                with self.assertRaises(FileExistsError):
                    main()
            lens = lens_from_record(json.loads((out/'field.json').read_text()),0,True)
            np.testing.assert_allclose(lens.R,self.basis,atol=1e-10)
            path.write_text('wrong,header\n')
            with self.assertRaises(ValueError):
                load_points(path)
