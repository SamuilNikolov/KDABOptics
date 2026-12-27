import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from . import shape_trials as shape
from .history_floor import (MODEL,components,credit,lower,maxima,predict,quantile,
                            validate)
from .history_results import layout,outcomes,summarize
from .rebound import fit
from .test_rebound import track


class HistoryTests(unittest.TestCase):
    def test_profiles_at_edges(self):
        t = np.array([-1.,0.,1.,2.,3.,6.])
        np.testing.assert_equal(shape.profile(t,'grow2'),[0.,0.,.5,1.,1.,1.])
        np.testing.assert_equal(shape.profile(t,'brief'),[0.,1.,1.,1.,0.,0.])
        np.testing.assert_equal(shape.profile(t,'reverse'),[0.,1.,1.,1.,-1.,-1.])
        with self.assertRaises(ValueError):
            shape.profile(t,'missing')

    def test_quantile_direction_and_validation(self):
        x = np.zeros((200,1))
        y = np.linspace(-1.,1.,len(x))
        weights = quantile(x,y)
        self.assertAlmostEqual(predict(x,weights)[0],.80,delta=.13)
        with self.assertRaises(ValueError):
            quantile(x,np.zeros(1))
        with self.assertRaises(ValueError):
            lower((np.zeros(1),0.,1.,True),-1.)

    def test_metadata_does_not_change_predictions(self):
        linked = track(40.,0.)
        a = np.zeros((12,len(shape.META)))
        a[:,3] = 1.
        b = a.copy()
        b[:,[0,1,2,4,5,6,7]] = 9.
        np.testing.assert_equal(shape.pack(a,linked)[:,len(shape.META):],
                                shape.pack(b,linked)[:,len(shape.META):])
        with self.assertRaises(ValueError):
            components(np.ones((4,3,22)),{})

    def test_all_signs_and_silent_prefixes_in_calibration(self):
        ns = np.array([0,2,0,1,0,2,0,0,0,0,0,0])
        v = np.array([2.,6.,4.,1.,3.])
        np.testing.assert_equal(maxima(v,ns,2),[6.,-np.inf])
        with self.assertRaises(ValueError):
            maxima(v,ns[:-1],2)

    def test_current_vs_historical_after_recovery(self):
        ns = np.array([0,2,2])
        labels = dict(current=np.array([20.,0.,-20.,-20.]),high=np.array([20.,20.,0.,0.]),
                      low=np.array([0.,0.,-20.,-20.]),verified=np.ones(4,bool),lag=np.arange(4.))
        d = np.array([15.,17.,-18.,0.])
        r = outcomes(d,ns,labels,np.array([20.]),10.)
        self.assertEqual(r['supported'][0],1)
        self.assertEqual(r['unsupported'][0],1)
        self.assertEqual(r['any_excess'][0],1)
        self.assertEqual(r['any_historic'][0],0)
        labels['verified'][1] = False
        self.assertEqual(credit(d,labels,True)[1],0.)
        self.assertTrue(outcomes(d,ns,labels,np.array([20.]),10.)['any_historic'][0])

    def test_early_and_wrong_sign_and_control_veto(self):
        ns = np.ones(3,int)
        labels = dict(current=np.array([0.,0.,-30.]),high=np.zeros(3),
                      low=np.array([0.,0.,-30.]),verified=np.ones(3,bool),lag=np.arange(3.))
        r = outcomes(np.array([12.,20.,-13.]),ns,labels,np.array([30.]),10.)
        self.assertEqual(r['supported'][0],0)
        self.assertEqual(r['excessive'][0],1)
        r = outcomes(np.array([0.,10.,13.]),ns,labels,np.array([30.]),10.)
        self.assertEqual(r['unsupported'][0],1)
        self.assertEqual(r['claimed'][0],1)

    def test_compressed_roundtrip_and_seed_check(self):
        seed = shape.SETS['dev'][1]
        count = len(shape.clips('train'))*len(shape.CASES)*3
        arms = [np.zeros((0,shape.WIDTH))]*count
        arms[0] = np.ones((2,shape.WIDTH))
        with TemporaryDirectory() as root:
            path = Path(root)/'a.gz'
            path.write_bytes(shape.encode(seed,arms))
            lengths,rows = shape.unpack(path,seed,'train')
            np.testing.assert_equal(rows,arms[0])
            self.assertEqual(lengths.sum(),2)
            with self.assertRaises(ValueError):
                shape.unpack(path,seed+1,'train')

    def test_joint_counts_are_per_clip(self):
        values = dict(triplets=np.ones(4),eligible=np.ones(4),supported=np.ones(4),
                      by6=np.zeros(4),any_excess=np.array([True,True,False,False]),
                      any_historic=np.zeros(4))
        rows = list(summarize('unit',('a','b'),2,{('fixed','age75'):values},.02,10.))
        self.assertEqual(rows[0]['groups'],2)
        self.assertEqual(rows[0]['triplets'],4)
        self.assertEqual(rows[0]['any_excess'],1)
        self.assertEqual(rows[0]['any_excess_pct'],50.)

    def test_frozen_cuts(self):
        spec = validate(json.loads(MODEL.read_text()))
        x = np.stack([fit(track(60.,0.)),fit(track(-60.,0.))])
        for method,component in components(x,spec['weights']).items():
            v = lower(component,spec['cuts']['fixed'][method][0])
            self.assertGreaterEqual(v[0],0.)
            self.assertLessEqual(v[1],0.)
        with self.assertRaises(ValueError):
            validate(dict(spec,levels=[.90]))
        self.assertEqual(layout('shape')[1].shape,(10800,))
