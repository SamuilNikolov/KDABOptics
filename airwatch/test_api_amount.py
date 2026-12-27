import json
import unittest

import numpy as np

from . import api_amount as amount
from . import api_hidden_results as results
from . import api_ramp_trials as ramps
from . import api_hidden_trials as base
from . import api_stream as stream
from .test_relative_clock import track


class AmountTests(unittest.TestCase):
    def test_api_stream_ignores_sample_fields(self):
        events = list(stream.demo(-110.))
        expected, = stream.Replay('DEMO').run(events)
        for e in events:
            if e['kind']=='report':
                e['data'].update(position_sample_s=500.,sample_counter_s=500.)
        actual, = stream.Replay('DEMO').run(events)
        self.assertEqual(expected,actual)
        self.assertLess(actual['signed_lower_m'],-10.)
        self.assertLess(abs(actual['estimates_m']['huber']+110.),7.)
        self.assertFalse(list(stream.Replay('DEMO').run(stream.demo(0.))))

    def test_api_stream_requires_comparison_time(self):
        events = list(stream.demo(0.))
        r = next(e['data'] for e in events if e['kind']=='report')
        del r['position_t']
        with self.assertRaises(ValueError):
            list(stream.Replay('DEMO').run(events))
        r['seen_pos'] = 9.
        self.assertFalse(list(stream.Replay('DEMO').run(events)))

    def test_observation_only(self):
        rows,_ = track(n=10,shift=120.,delay=0.)
        # No candidate may use reference or timing labels.
        x = np.zeros((len(rows),len(base.POLICIES),len(base.FEATURES)))
        meta = np.zeros((len(rows),len(base.anchor.META)))
        a = amount.inputs((meta,rows,x,np.array([10])))
        b = amount.inputs((meta+98.,rows,x,np.array([10])))
        for key in a:
            np.testing.assert_equal(a[key],b[key])
        self.assertTrue(len(a['end']))
        spec = amount.validate(json.loads(amount.MODEL.read_text()))
        for _,p in amount.estimates(a,spec):
            self.assertTrue((np.sign(a['floor'])*p>=abs(a['floor'])).all())

    def test_every_release_counts_for_limits(self):
        ns = np.ones(27,int)
        ns[1] = 2
        y = np.zeros(ns.sum())
        y[1:3] = 30.
        truth = dict(current=y,lag=np.zeros_like(y),verified=np.ones(len(y),bool))
        j = np.array([1,2])
        point = np.array([30.,38.])
        outcome = results.evaluate(ns,truth,j,np.array([12.,33.]),point)
        self.assertTrue(outcome['within5'][0,0])
        self.assertFalse(outcome['bounded'][0,0])
        self.assertTrue(outcome['any_excess'][0])
        with self.assertRaises(ValueError):
            results.evaluate(ns,truth,j,np.array([12.,40.]),point)
        with self.assertRaises(ValueError):
            results.evaluate(ns,truth,j[::-1],None,point)

    def test_group_layout(self):
        self.assertEqual(len(set(ramps.CASES)),9)
        for panel in ('ramp','api'):
            masks = list(results.masks(panel,10800))
            np.testing.assert_equal(sum(x for _,x in masks[1:10]),np.ones(10800))
            bands = [x for k,x in masks if k[0].isdigit()]
            self.assertEqual([int(x.sum()) for x in bands],[2700]*4)
            np.testing.assert_equal(sum(bands),np.ones(10800))
        with self.assertRaises(ValueError):
            ramps.design('test',858001,ramps.clips('test')[0])

    def test_no_reverse_after_bad_first(self):
        ns = np.ones(27,int)
        ns[1] = 2
        y = np.zeros(ns.sum())
        y[1:3] = 50.
        truth = dict(current=y,lag=np.zeros_like(y),verified=np.ones(len(y),bool))
        score = results.evaluate(ns,truth,np.array([1,2]),None,np.array([-50.,50.]))
        self.assertTrue(score['reversed'][0,0])
        self.assertFalse(score['supported'][0,0])
