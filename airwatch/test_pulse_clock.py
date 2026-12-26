import unittest

from .freshness_trials import draw
from .pulse_clock import NAMES,evidence,warnings
from .pulse_results import calibrate,compare,observed
from .pulse_trials import CASES,schedule,trial


class PulseTests(unittest.TestCase):
    def test_gap_ambiguity_and_direction(self):
        base = [-2.,-1.5,-1.,-.5,0.,.5,1.,1.5]
        def response(shift,value):
            stamps = [t-shift if t<0 else t for t in base]
            return evidence(stamps,.5+shift,value,60.,4.)
        self.assertAlmostEqual(response(.5,-30.)['phase'],0.)
        self.assertGreater(response(.25,-15.)['phase'],1.9)
        self.assertGreater(response(.30,-18.)['aligned'],response(.30,18.)['aligned'])
        self.assertGreater(response(-.28,16.)['aligned'],response(-.28,-16.)['aligned'])

    def test_no_support_and_bad_times(self):
        self.assertIsNone(evidence([-1.,0.,1.],1.,25.,50.,5.))
        self.assertFalse(any(warnings(None,{}).values()))
        for stamps in ((0.,-.1),(float('nan'),),[0.]*129):
            with self.assertRaises(ValueError):
                evidence(stamps,1.,25.,50.,5.)
        with self.assertRaises(ValueError):
            list(calibrate([dict(seed=793008,name='unknown')]))

    def test_harm_without_credit_for_muting_control(self):
        event = dict(receipts=[-2.,-1.5,-1.,0.,.5,1.],gap=1.,value=-25.,
                     sd=4.,speed=40.,verified=True,early=False)
        self.assertEqual(observed(event),observed(dict(event,early=True,verified=False)))
        arms = {'0':event,'1':None,'-1':event}
        for _,result in compare(arms,dict.fromkeys(NAMES,-100.)):
            self.assertEqual(result['flagged_false'],1)
            self.assertEqual(result['lost_accurate'],1)
            self.assertEqual(result['lost_behind'],1)
            self.assertEqual(result['paired'],0)
            self.assertEqual(result['lost_paired'],0)

    def test_negative_control_has_same_timestamps(self):
        name = 'cross_42_750'
        scene = draw(name,123,None,None)
        rows = {c:(source,events) for c,_,source,events,_ in schedule(scene,name,123)}
        self.assertEqual(rows['normal'][1],rows['state_age'][1])
        self.assertFalse((rows['normal'][0]['point']==rows['state_age'][0]['point']).all())
        items = list(trial(scene,name,123))
        self.assertEqual(tuple(r['case'] for r in items),CASES)
        self.assertTrue(any(r['arms']['1'] for r in items))
        for r in items:
            for event in r['arms'].values():
                if event:
                    self.assertEqual(event['receipts'],sorted(event['receipts']))
                    observed(event)
