import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from .forward_run import VIEWS
from .speed_gate import FEATURES,POLICIES,estimates,features,load,weights
from .speed_gate_report import evaluate
from .speed_gate_train import FIRST,N,examples,logistic,probability


def point(sign=1.):
    return dict(raw=sign*40.,combined=sign*28.,velocity=sign*2.3,
                optical_mps=sign*2.,joint=sign*2.1,information=9.,
                scatter=.85,sigma=4.,n=10,consensus=True)


class GateTests(unittest.TestCase):
    def test_sign_invariance_and_unavailable_inputs(self):
        spec = load()
        x,y = point(),point(-1.)
        y.update(seed=77,name='unused',case='velocity',early=True,
                 size=789,verified=False,time=100.)
        np.testing.assert_array_equal(features(x),features(y))
        first,second = estimates(x,spec),estimates(y,spec)
        self.assertEqual(tuple(first),POLICIES)
        for key,v in first.items():
            self.assertEqual(v,-second[key])
            self.assertTrue(28.<=v<=40.)
        self.assertEqual(first['cautious'],28.)
        batch = {k:np.array([a,y[k]]) for k,a in x.items()}
        for key,v in estimates(batch,spec).items():
            np.testing.assert_allclose(v,[first[key],second[key]])

    def test_missing_or_conflicting_evidence(self):
        for change in (dict(information=0.),dict(combined=-1.),dict(raw=0.)):
            x = dict(point(),**change)
            self.assertTrue(all(w==0. for w in weights(x,load()).values()))

    def test_reject_evaluation_samples_and_unbalanced_range(self):
        base = dict(role='train',seed=FIRST,name='training',arms={})
        for change in (dict(role='test'),dict(seed=FIRST-1),dict(seed=FIRST+N),
                       dict(name=VIEWS[0])):
            with self.assertRaises(ValueError):
                list(examples(dict(base,**change)))
        for a,b in ((-18,36),(1,37),(0,18),(18,55)):
            with self.assertRaises(ValueError):
                list(evaluate(None,a,b,load()))

    def test_schema_validation(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)/'model.json'
            for key,value in [('sd',[0.]*len(FEATURES)),('coef',[0.]),('intercept',float('inf'))]:
                model = load()
                model['fault'][key] = value
                path.write_text(json.dumps(model))
                with self.assertRaises(ValueError):
                    load(path)

    def test_fit_on_separable_sample_with_constant_feature(self):
        x = np.column_stack((np.arange(100),np.ones(100)))
        y = np.arange(100)>=50
        p = probability(x,logistic(x,y))
        self.assertTrue((p[:50]<.5).all() and (p[50:]>.5).all())
        with self.assertRaises(ValueError):
            logistic(x,np.ones(100))
