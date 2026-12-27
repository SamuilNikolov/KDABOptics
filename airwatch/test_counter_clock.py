import json
import unittest

import numpy as np

from . import counter_clock as rules
from . import relative_clock as model
from . import relative_stream as stream
from .test_relative_clock import track


class CounterTests(unittest.TestCase):
    def test_elapsed_only_and_missing(self):
        tags = np.arange(5.)
        other = tags+1000.
        other[2] = np.nan
        np.testing.assert_equal(rules.agreement(tags,other,.2),[False,True,False,False,True])
        other[2] = 1002.
        other[3:] -= .9
        np.testing.assert_equal(rules.agreement(tags,other,.2),[False,True,True,False,True])
        with self.assertRaises(ValueError):
            rules.agreement(tags,other,-.2)

    def test_incremental_parity_and_origin(self):
        rows,tags = track()
        spec = model.validate(json.loads(model.MODEL.read_text()))
        for key,_,z,d in rules.paired(rows,np.array([len(rows)]),tags,tags+42.,spec):
            live = stream.First(key,spec)
            results = [live.push(row,a+888.,a-200.) for row,a in zip(rows,tags,strict=True)]
            j = np.flatnonzero(z>spec['cuts']['nominal']['learn'])[0]
            self.assertEqual(j,3)
            self.assertAlmostEqual(results[j]['estimate_m'],d[j])
            self.assertEqual(sum(x is not None for x in results),1)

    def test_no_fallback_or_reset_bridge(self):
        rows,tags = track()
        live = stream.First()
        self.assertFalse(any(live.push(row,a) for row,a in zip(rows,tags,strict=True)))
        live = stream.First()
        rows[3,1] = 1.
        self.assertFalse(any(live.push(row,a,a) for row,a in zip(rows,tags,strict=True)))
        with self.assertRaises(ValueError):
            live.push(rows[-1],1.,1.)

    def test_demo_and_common_fault(self):
        def run(amount,fault='none'):
            return list(stream.Replay('DEMO').run(stream.demo(amount,fault)))
        self.assertFalse(run(0.))
        self.assertFalse(run(0.,'primary'))
        self.assertTrue(run(0.,'both'))
        for amount in (-44.,44.):
            r, = run(amount)
            self.assertLess(abs(r['estimate_m']-amount),1.)
            self.assertGreaterEqual(r['decision_s'],r['comparison_s'])

    def test_conflicting_repeat(self):
        event = next(e for e in stream.demo(0.) if e['kind']=='report')
        other = dict(event,data=dict(event['data'],sample_counter_s=0.))
        replay = stream.Replay('DEMO')
        with self.assertRaises(ValueError):
            list(replay.run([event,event,other]))
        self.assertEqual(len(replay.pending),1)
        with self.assertRaises(ValueError):
            list(stream.Replay('DEMO').run([dict(event,data=dict(event['data'],position_token=-1))]))

    def test_stale_velocity_breaks_change_evidence(self):
        events = list(stream.demo(44.))
        sample = next(e['data'] for e in events
                      if e['kind']=='report' and e['data']['position_token']==6)
        sample['velocity_t'] = sample['position_t']-2.
        self.assertFalse(list(stream.Replay('DEMO').run(events)))
        sample['velocity_t'] = sample['t']+.1
        with self.assertRaises(ValueError):
            list(stream.Replay('DEMO').run(events))
