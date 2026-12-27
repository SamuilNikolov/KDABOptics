import unittest

import numpy as np

from .distance_model import GRID,FIELDS,choose,decisions,features,load,validate,targets
from .distance_results import groups,score
from .distance_stream import replay
from .distance_train import fit
from .distance_trials import CASES,FIRST,N,conditions,design
from .freshness_trials import draw
from .position_stream import tape
from .split_scan_trials import META


def example():
    row = dict(distance=60.,speed=25.,sigma=3.,z=20.,scatter=1.,advantage=20.,
               boundary=60.,pre=2.,post=3.,projection=15.,path_gain=10.,
               alignment=1.,level=15.,change=15.)
    return np.array([[row.get(k,0.) for k in FIELDS]],dtype='<f4')


class DistanceTests(unittest.TestCase):
    def test_labels_and_causality(self):
        d = np.array([-30.,30.,30.,-30.,30.])
        y = targets(d,np.array([-26.,26.,-26.,-26.,0.]),np.array([1,1,1,0,1],bool))
        np.testing.assert_array_equal(y[0],y[1])
        self.assertTrue(y[0,0])
        self.assertEqual(y[2:].sum(),0.)
        self.assertTrue(y[0,:-1][GRID==-8.].item())
        self.assertFalse(y[0,:-1][GRID==2.].item())

    def test_no_context_or_sign_leakage(self):
        x = example()
        for bad in (np.column_stack((x,np.zeros((1,len(META))))),x*np.nan):
            with self.assertRaises(ValueError):
                features(bad)
        models = load()['models']
        a = decisions(x,models)
        x[0,FIELDS.index('distance')] *= -1.
        x[0,FIELDS.index('pre')] = 8.
        x[0,FIELDS.index('post')] = 7.
        for name,(s,d) in decisions(x,models).items():
            np.testing.assert_array_equal(s,a[name][0])
            np.testing.assert_array_equal(d,-a[name][1])

    def test_action_limits(self):
        x = np.array([8.,50.,50.])
        p = np.zeros((len(x),len(GRID)+1))
        p[:2,:-1][:,GRID==-20.] = .95
        np.testing.assert_array_equal(choose(x,p)[1],[8.,30.,50.])
        np.testing.assert_array_equal(choose(x,p,6.)[1],x)
        model = load()
        model['models']['motion']['sd'][0] = 0.
        with self.assertRaises(ValueError):
            validate(model)

    def test_same_decision_counterfactual(self):
        x = np.tile(example(),(3,1))
        x[1:,FIELDS.index('distance')] *= -1.
        a = np.column_stack((np.tile([1.,0.,1.,0.,0.],(3,1)),x))
        spec = load()
        spec['cuts']['optical'] = 0.
        bank = score(a,np.array([0,1,2]),np.array([60.,-60.,-60.]),spec)
        for key in ('response','false','early','wrong','eligible','paired'):
            np.testing.assert_array_equal(bank['unchanged'][key],bank['optical'][key])
        self.assertEqual(bank['optical']['paired'].item(),2)

    def test_training_determinism_and_stop(self):
        x = np.random.default_rng(802).normal(size=(32,3))
        y = (np.random.default_rng(3).random((32,len(GRID)+1))>.5).astype(float)
        self.assertEqual(fit(x,y,epochs=2),fit(x,y,epochs=2))
        with self.assertRaises(InterruptedError):
            fit(x,y,stop=lambda:True)

    def test_cases_and_strata(self):
        a = 'cross_40_750'
        scene = draw(a,FIRST,None,None)
        self.assertEqual([r[0] for r in conditions(scene,a,FIRST)],list(CASES))
        for case,size,offset,mask in groups():
            self.assertTrue(mask.any())
            self.assertEqual(len(set(mask.reshape(N//12,-1).sum(axis=1))),1)
        with self.assertRaises(ValueError):
            design(FIRST-1,a)

    def test_stream_prefix_and_frame_requirement(self):
        model = load()
        data = list(tape('diamond','cancellation'))
        def run(events):
            return replay(events,'DEMO',model,'direction')
        out = run(data)
        self.assertAlmostEqual(out['along_m'],26.48,places=2)
        self.assertEqual(out,run([r for r in data if r['arrival_s']<=out['emitted_s']]))
        self.assertIsNone(run([r for r in data if r['kind']!='frame']))
        self.assertIsNone(run(tape('diamond','hidden')))
        self.assertIsNone(replay(data,'OTHER',model))
