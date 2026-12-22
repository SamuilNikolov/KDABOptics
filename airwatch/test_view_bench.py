import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from .view_bench import aspect_deg,bins,fit,projected,readout,load_results


class ViewTests(unittest.TestCase):
    def test_head_on_pitch_and_tail(self):
        delta = np.tile([10,0,0],(4,1))
        noses = [[-1,0,0],[-1,0,1],[0,1,0],[1,0,0]]
        np.testing.assert_allclose(aspect_deg(noses,delta),[0,45,90,180],atol=1e-7)
        with self.assertRaises(ValueError):
            aspect_deg([[0,0,0]],[[2,3,4]])

    def test_projection_full_outline_or_zero(self):
        points = np.array([[[10,-1,0],[10,1,0]],[[10,0,0],[10,0.5,6]],
                           [[10,0,0],[10,11,0]],[[10,1,0],[-1,2,0]]],float)
        q = fit(points,np.eye(3),'pinhole')
        np.testing.assert_allclose(projected([q],'pinhole',90),[.1,0,0,0])
        a = fit(points,np.eye(3),'equidistant')
        w = projected([a],'equidistant',180)
        self.assertAlmostEqual(w[0],2*np.arctan(.1)/np.pi)
        self.assertTrue(w[1]>0 and w[2]>0 and w[3]==0)
        with self.assertRaises(ValueError):
            projected([q],'pinhole',180)

    def test_two_eyes_take_best_only_once(self):
        first = np.array([.4,.9,.3]),np.array([.1,.1,.3])
        second = np.array([.4,.2,.9]),np.array([.4,.1,.5])
        np.testing.assert_allclose(projected([first,second],'pinhole',60),
                                   np.array([.4,.1,.3])/(2*np.tan(np.pi/6)))

    def test_bins_are_disjoint_at_boundaries(self):
        values = list(bins(np.array(['DA42']*5),np.array([0,8,10,12,15]),np.array([0,100,120,160,200])))
        for field in ('nose_deg','width_px'):
            selected = [mask for a,k,_,_,mask in values if a=='DA42' and k==field]
            np.testing.assert_array_equal(np.stack(selected),np.eye(5,dtype=bool))

    def test_identity_and_clock_checks(self):
        row = dict(clip='x_y',frame=1,found='True',prediction='DA42',angle='0.01',
                   visual_identified='True',visual_correct='False')
        self.assertEqual(readout(row,'DA62'),('wrong',.01))
        for key,value in [('found','False'),('angle','NaN'),('visual_correct','True')]:
            with self.assertRaises(ValueError):
                readout(dict(row,**{key:value}),'DA62')
        with TemporaryDirectory() as d:
            folder = Path(d)
            with (folder/'frames.csv').open('w',newline='') as f:
                writer = csv.DictWriter(f,fieldnames=row)
                writer.writeheader()
                writer.writerow(row)
            expected = {('DA62','landing'):dict(clip='x/y',visible=1,wrong=1,missed=0,correct=0,abstained=0)}
            self.assertEqual(load_results(folder,{'x/y':('DA62','landing',[1])},expected),[('wrong',.01)])
            with self.assertRaisesRegex(ValueError,'unmatched frame'):
                load_results(folder,{'x/y':('DA62','landing',[0])},expected)
            with self.assertRaisesRegex(ValueError,'incomplete'):
                load_results(folder,{'x/y':('DA62','landing',[1,2])},expected)
