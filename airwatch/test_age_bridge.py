import json
from pathlib import Path
import unittest

import numpy as np

from .age_bridge import BASE,NAMES,observe,predict
from .age_bridge_fit import train
from .age_bridge_results import classify,score
from .age_transfer_trials import draws,rows,FIRST
from .freshness_trials import draw
from .test_age_profile import turn
from .test_velocity_fit import fixture


class BridgeAgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads((Path(__file__).resolve().parents[1]/
                              'docs/metrics/pulse/bridge.json').read_text())

    def test_positive_for_current_and_negative_for_delayed_velocity(self):
        for old in (False,True):
            sample = observe(*turn(old))
            self.assertTrue(sample['strong'] and sample['supported'])
            for value in sample['scores']:
                self.assertGreater((-1 if old else 1)*value,0.)
            self.assertEqual(tuple(predict(sample,self.spec)),NAMES)

    def test_zero_acceleration_and_poor_projection_abstain_under_guard(self):
        a,b,c = fixture(-1.,bias=0.,size=22.5)
        a['speed'] = 45.
        c['views'] = [(t,[0.,1.,0.],0.) for t,_,_ in c['views']]
        x = observe(a,b,c)
        self.assertFalse(x['strong'] or x['supported'])
        self.assertAlmostEqual(x['scores'][0],0.,places=7)
        self.assertTrue(all(not used for (_,rule),used in classify(x,self.spec).items()
                            if rule=='strong'))

    def test_translation_time_and_future_samples(self):
        a,b,c = turn(False)
        x = observe(a,b,c)
        offset = [21000.,35000.,-5400.]
        c['fixes'] = [(t+10300.,p+offset,v) for t,p,v in c['fixes']]+[None]
        c['views'] = [(t+10300.,q,z) for t,q,z in c['views']]+[None]
        c['eye'] = offset
        a.update(seed=12,case='age',verified=True,early=True)
        y = observe(a,b,c)
        np.testing.assert_allclose(x['scores'],y['scores'],atol=1.e-7)

    def test_estimator_ignores_pair_and_labels(self):
        name = 'cross_40_750'
        case = next(rows(draw(name,133,None,None),name,133))
        events = case['events']
        before = list(score(events,'onset',self.spec))
        self.assertEqual(len(before),len(NAMES)*6)
        events['spatial'] = None
        after = list(score(events,'onset',self.spec))
        self.assertEqual([r['age_called'] for _,r in before],[r['age_called'] for _,r in after])
        self.assertTrue(all(not r['pairs'] for _,r in after))
        with self.assertRaises(ValueError):
            train([dict(seed=FIRST,name=name)])
        with self.assertRaises(ValueError):
            predict(observe(*turn(False)),dict(self.spec,base=list(reversed(BASE))))

    def test_switch_polarity_and_distinct_control(self):
        name = 'cross_40_750'
        scene = draw(name,133,None,None)
        for case,sign,start,arms,_,_ in draws(scene,name,133):
            age,shift,quiet = (arms[k] for k in ('age','spatial','control'))
            np.testing.assert_allclose(age['point'],shift['point'])
            delta = np.linalg.norm(shift['point']-quiet['point'],axis=1)
            active = (age['pulse']>=start) if sign=='onset' else (age['pulse']<start)
            self.assertTrue((delta[active]>0.).all())
            np.testing.assert_allclose(delta[~active],0.)
            np.testing.assert_allclose(age['velocity'],quiet['velocity'],atol=1.e-7)
