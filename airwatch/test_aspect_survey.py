import csv
import unittest
import numpy as np

from .aspect_survey import ACTORS,ASPECTS,BASES,design
from .baseline_survey import LENGTHS,sweep
from .check_weather_grid import ROOT


class TestSurvey(unittest.TestCase):
    def test_separation_matches_rays(self):
        rays=np.array([[500.,3500.,30.],[-1200.,2500.,150.]])
        angles=np.asarray(list(sweep(rays,250)))
        self.assertEqual(angles.shape,(360,2))
        for a in (0,8,87,191,272,359):
            second=rays-250*np.array([np.sin(np.radians(a)),np.cos(np.radians(a)),0.])
            direct=np.arctan2(np.linalg.norm(np.cross(rays,second),axis=1),np.sum(rays*second,axis=1))
            np.testing.assert_allclose(angles[a],np.degrees(direct),atol=1e-10)
        with self.assertRaises(ValueError):
            list(sweep(rays,4000))

    def test_wrap(self):
        positions=np.array([[-2.,1000.,20.],[2.,1000.,20.]])
        spec,lens=design(np.zeros(3),positions)
        self.assertAlmostEqual(spec['heading'],0.)
        self.assertEqual(spec['fov'],4.)
        self.assertTrue(lens.project(positions)[1].all())

    def test_published_geometry(self):
        with (ROOT/'aspect_survey.csv').open(newline='') as f:
            views=list(csv.DictReader(f))
        self.assertEqual(len(views),20)
        self.assertEqual({(r['aircraft'],r['aspect'],r['baseline']) for r in views},
                         {(a,s,b) for a in ACTORS for s in ASPECTS for b in BASES})
        for r in views:
            self.assertEqual(int(r['slots']),480)
            self.assertEqual(int(r['visible']),480)
            self.assertEqual(int(r['scheduled_probes']),3840)
            self.assertLessEqual(int(r['paired_probes']),8*int(r['eligible']))
            self.assertEqual(int(r['eligible'])==480,float(r['minimum_deg'])>=1)
            for k in ('along_m','vertical_m','range_m'):
                self.assertEqual(bool(r['median_abs_'+k]),int(r['paired_probes'])>0)
            if r['aspect']=='broadside':
                self.assertLess(abs(float(r['radial_mps'])),.1)
            else:
                self.assertGreater(float(r['radial_mps']),30)
        with (ROOT/'baseline_survey.csv').open(newline='') as f:
            winners=list(csv.DictReader(f))
        self.assertEqual(tuple(int(r['length_m']) for r in winners),LENGTHS)
        for r in winners:
            self.assertEqual(int(r['scheduled']),4800)
            self.assertEqual(int(r['complete_passages'])==10,int(r['supported'])==4800)
            self.assertEqual(float(r['minimum_deg'])>=1,int(r['supported'])==4800)
            self.assertLessEqual(float(r['neighbor_min_deg']),float(r['minimum_deg']))
