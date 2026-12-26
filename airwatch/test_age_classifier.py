import json
from pathlib import Path
import unittest

import numpy as np

from .age_classifier import METHODS,MODELS,apply_model,batch,classify,features
from .age_classifier_fit import model,train
from .age_classifier_results import metrics,step_size
from .age_evidence import KEYS,reduce_event
from .age_evidence_cache import validate
from .age_exposures import Exposures
from .test_age_exposures import sample


def point(sign=-1,s=1.):
    return dict(sign=sign,scores=[s]*len(KEYS),signal=.6,disagreement=.5,
                linked=True,projected=True)


class ClassifierTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1]/'docs/metrics/pulse/classifier.json'
        cls.spec = json.loads(path.read_text())

    def test_batch_independence(self):
        a,b = point(),point(1,-.4)
        expected = batch([a],self.spec)[0]
        fake = dict(a,seed=1,name='test',angle=17,direction='recovery',eligible=True,
                    case='drift',absolute_t=29.,truth=-20.,other=b)
        np.testing.assert_allclose(batch([b,fake,b,a],self.spec)[1],expected)
        self.assertEqual(classify(a,self.spec),classify(fake,self.spec))
        for m in METHODS:
            v = classify(a,self.spec)[m]
            self.assertGreaterEqual(v['nominal'],v['screen'])
            self.assertGreaterEqual(v['screen'],v['strict'])

    def test_signed_training_direction_and_split_isolation(self):
        pairs = [(point(s=-.5),point(s=1.)) for _ in range(60)]
        for key in MODELS:
            params = model(pairs,key)
            x = np.array([features(a,key!='motion') for a in pairs[0]])
            lhs,rhs = apply_model(x,params)
            self.assertLess(lhs,0.)
            self.assertGreater(rhs,0.)
        with self.assertRaises(ValueError):
            train([dict(seed=800001,name='held',case='clean',direction='onset',horizon=0.)],[])
        with self.assertRaises(ValueError):
            validate([],'replicate')

    def test_bad_score_fails_closed(self):
        for x in (dict(point(),scores=[1.]),point(0),point(s=float('nan'))):
            with self.assertRaises(ValueError):
                batch([x],self.spec)
        with self.assertRaises(ValueError):
            batch([],dict(self.spec,keys=[]))

    def test_event_drops_history_and_association_key(self):
        first,update,audit,frames = sample()
        first['estimate'] = -22.5
        e = reduce_event(first,update,audit,Exposures(frames))
        self.assertEqual(set(e),{'scores','disagreement','signal','linked','projected','sign'})
        self.assertEqual(len(e['scores']),len(KEYS))
        self.assertTrue(e['linked'])
        self.assertTrue(np.isfinite(batch([e],self.spec)).all())

    def test_score_denominators_and_controls(self):
        row = dict(observed=dict(age=point(),spatial=point(),control=None),
                   eligible=dict(age=True,spatial=True),direction='onset')
        contaminated = dict(row,observed=dict(row['observed'],control=point()))
        rows = [row,row,contaminated,row]
        truth = [(-25.,-30.),(-25.,-19.99),(-25.,-27.),(-25.,-25.)]
        flags = np.array([[0,1,0],[1,1,0],[1,1,0],[0,0,0]],bool)
        out = metrics(rows,truth,flags)
        for k,n in dict(pairs=4,valid=3,control_response=1,control_called=0,
                        spatial_called=2,within5_raw=2,within5=1,tp=3,fp=2).items():
            self.assertEqual(out[k].sum(),n,k)

    def test_metres_are_signed_at_transition(self):
        axis = np.array([[1.,0.,0.],[0.,1.,0.]])
        quiet = dict(axis=axis,pulse=np.array([4.,5.]),point=axis*42.)
        for x,truth in (([0.,-25.],-25.),([-22.,0.],22.)):
            arms = dict(control=quiet,spatial={'point':quiet['point']+axis*np.array(x)[:,None]})
            self.assertAlmostEqual(step_size(4.5,arms),truth)
            with self.assertRaises(ValueError):
                step_size(6.,arms)
