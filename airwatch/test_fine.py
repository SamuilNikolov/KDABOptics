import itertools
import json
import unittest

import numpy as np

from .fine_model import (MODEL,METHODS,MODES,features,gather,scores,select,
                         thresholds,validate)
from .fine_results import measure,slices
from .fine_trials import CASES,SETS,SIZES,OFFSETS,design
from .split_scan import FIELDS
from .split_scan_trials import META,WIDTH


class FineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = validate(json.loads(MODEL.read_text()))

    def test_balanced_seeds_and_layout(self):
        _,start,n = SETS['test']
        for i in range(start,start+n,12):
            self.assertCountEqual([design('test',j) for j in range(i,i+12)],
                                  list(itertools.product(SIZES,OFFSETS)))
        for case,m,dt,mask in slices():
            self.assertIn(case,CASES)
            self.assertEqual(mask.sum(),300 if m!='all' else 400 if dt!='all' else 1200)
            self.assertEqual(len(np.unique(mask.reshape(10,-1).sum(1))),1)
        with self.assertRaises(ValueError):
            design('test',start-1)
        with self.assertRaises(ValueError):
            gather(None,'combined')

    def test_worst_per_control_including_silence(self):
        lengths = np.zeros((100,len(CASES),3),int)
        lengths[:10,CASES.index('ms50'),0] = 2
        lengths[:10,CASES.index('jump'),0] = 1
        lengths[:10,CASES.index('drift'),0] = 1
        lengths[:10,CASES.index('ms50'),1] = 1
        values = np.ravel([[i,-1.,99.,999.,i+10.] for i in range(10)])
        self.assertEqual(thresholds(values,lengths.ravel()),dict(tag=8.,union=18.))
        with self.assertRaises(ValueError):
            thresholds(np.array([]),np.zeros(3*len(CASES),int))

    def test_ignores_labels_indices_and_padded_rows(self):
        x = np.ones((2,len(FIELDS)))
        x[:,FIELDS.index('z')] = 8.
        x[:,FIELDS.index('distance')] = 15.
        x[:,FIELDS.index('extra')] = 0.
        x[1,FIELDS.index('pre')] = 9.
        x[1,FIELDS.index('post')] = 5.
        for key,v in scores(x,self.spec['weights']).items():
            self.assertAlmostEqual(v[0],v[1])
        with self.assertRaises(ValueError):
            features(np.ones((2,WIDTH)))
        for field in ('alignment','path_gain','projection','sigma'):
            y = x.copy()
            y[:,FIELDS.index(field)] = 0.
            for value in scores(y,self.spec['weights']).values():
                self.assertTrue(np.all(np.isneginf(value)))

    def test_frozen_selection_and_guardrails(self):
        first = dict.fromkeys(FIELDS,1.)
        first.update(distance=13.,extra=0.,z=8.)
        second = dict(first,distance=-21.,z=10.)
        for mode in MODES:
            self.assertEqual(select([first,second],self.spec,'z',mode)['along_m'],13.)
            self.assertIsNone(select([],self.spec,'camera',mode))
            self.assertIsNone(select([dict(first,extra=1.)],self.spec,'single',mode))
        with self.assertRaises(ValueError):
            validate(dict(self.spec,fields=list(META)+list(FIELDS)))
        with self.assertRaises(ValueError):
            select([first],self.spec,'z','jump')
        with self.assertRaises(ValueError):
            validate(dict(self.spec,cut=dict(self.spec['cut'],z=dict(tag=2.,union=1.))))

    def test_silent_histories_and_early_hits(self):
        a = np.ones((2,WIDTH))
        a[:,len(META)+FIELDS.index('distance')] = [15.,-15.]
        a[:,len(META)+FIELDS.index('z')] = 8.
        a[1,META.index('early')] = 0.
        records,cuts = measure(a,np.array([0,1,1,0,0,0]),np.array([15.,-15.]),self.spec)
        self.assertEqual(len(cuts),len(METHODS)*len(MODES)+2)
        self.assertEqual(records['tag_z']['early'].tolist(),[1,0])
        self.assertEqual(records['tag_z']['within5'].tolist(),[1,0])
        self.assertEqual(records['tag_z']['n'].tolist(),[2.,2.])
