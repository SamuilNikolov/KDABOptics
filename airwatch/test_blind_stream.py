import unittest

import numpy as np

from .blind_stream import First,Replay,demo
from .test_rebound import track


class StreamTests(unittest.TestCase):
    def test_hidden_age_and_step(self):
        self.assertEqual(list(Replay('DEMO').run(demo(0.))),[])
        events = list(demo(-65.))
        for event in events:
            if event['kind']=='report':
                self.assertNotIn('position_sample_s',event['data'])
        result, = Replay('DEMO').run(events)
        self.assertEqual(result['direction'],'behind')
        self.assertGreaterEqual(result['comparison_s'],8.2)
        self.assertLessEqual(result['exposure_s'],result['decision_s'])
        self.assertLess(result['interval_m'][0],-65.)
        self.assertGreater(result['interval_m'][1],-65.)
        missing = [e for e in events if e['kind']!='frame']
        self.assertEqual(list(Replay('DEMO').run(missing)),[])

    def test_does_not_consume_supplementary_clock(self):
        a = list(demo(-100.))
        b = [dict(e,data=dict(e['data'],position_sample_s=-300.))
             if e['kind']=='report' else e for e in a]
        stream = Replay('DEMO')
        values = [v for item in b for v in stream.run([item])]
        self.assertEqual(values,list(Replay('DEMO').run(a)))
        self.assertEqual(len(values),1)

    def test_resets_and_order(self):
        x = track(-100.,0.)
        live = First()
        live.push(x[0])
        live.push(x[1])
        with self.assertRaises(ValueError):
            live.push(x[1])
        live.push(np.zeros(14))
        self.assertEqual(len(live.history),0)
        with self.assertRaises(ValueError):
            live.push(np.zeros(13))
        self.assertEqual(len([v for a in x if (v:=live.push(a)) is not None]),1)
        self.assertIsNone(live.push(x[0]))
