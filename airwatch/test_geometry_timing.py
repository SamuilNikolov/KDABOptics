import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import copyfile

from . import geometry_timing as study


class GeometryTimingTests(unittest.TestCase):
    def test_projection(self):
        station = dict(height_m=0,range_m=100,speed_mps=40,climb_mps=0,aspect_deg=0)
        self.assertAlmostEqual(study.transverse(station),0.)
        self.assertAlmostEqual(study.transverse(dict(station,aspect_deg=90)),40.)
        self.assertAlmostEqual(study.transverse(dict(station,aspect_deg=180)),0.)
        self.assertAlmostEqual(study.transverse(dict(station,climb_mps=3)),3.)

    def test_steep(self):
        station = dict(height_m=60,range_m=100,speed_mps=40,climb_mps=30,aspect_deg=180)
        self.assertAlmostEqual(study.transverse(station),0.)
        self.assertAlmostEqual(study.transverse(dict(station,aspect_deg=0)),48.)
        self.assertAlmostEqual(study.transverse(dict(station,aspect_deg=0,height_m=-60)),0.)
        for k,v in [('height_m',101),('climb_mps',float('nan')),('speed_mps',-1),('range_m',0)]:
            with self.assertRaises(ValueError):
                study.transverse(dict(station,**{k:v}))

    def test_grading(self):
        r = dict(time=[None,None,2.,2.01,1.,1.],aligned=[False,False,True,True,True,False],
                 error=[None,None,5.,1.,5.01,1.],early=False)
        self.assertEqual([study.grade(r,i) for i in range(1,6)],[0,4,2,3,1])
        self.assertEqual(study.grade(dict(r,early=True),2),1)
        r['time'][0] = 1.
        self.assertEqual(study.grade(r,2),1)

    def test_archive(self):
        self.assertEqual(study.audit(),3220*9*10)
        with TemporaryDirectory() as folder:
            dest = Path(folder)
            for name in ('paired.csv','summary.csv','manifest.json'):
                copyfile(study.OUT/name,dest/name)
            with (dest/'paired.csv').open('ab') as stream:
                stream.write(b'0')
            with self.assertRaisesRegex(ValueError,'changed table'):
                study.audit(dest)

    def test_station_mismatch_and_missing_values(self):
        data = study.rows(study.OUT/'paired.csv')[:1]
        stations = study.rows(study.SOURCE/'stations.csv')[:1]
        for change,match in [({'station':1},'station'),({'transverse_mps':-1},'velocity'),
                             ({'nominal_0':'5'*10},'response'),({'nominal_0':'0'*9},'shorter'),
                             ({},'summary')]:
            with self.assertRaisesRegex(ValueError,match):
                study.aggregate([dict(data[0],**change)],stations,[])
