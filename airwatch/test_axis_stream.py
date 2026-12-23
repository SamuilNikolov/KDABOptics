import json
import unittest

from .axis_stream import ArrivalQueue,stream
from .test_rate_stream import inputs


class AxisStreamTests(unittest.TestCase):
    def test_constant_and_selected_streams(self):
        for mode in ('constant','selected'):
            rows = list(stream(inputs(),ArrivalQueue(),'A',model=mode))
            json.dumps(rows,allow_nan=False)
            self.assertEqual(len(rows),50)
            good = [r for r in rows if r['status']=='estimated']
            self.assertEqual([r['t'] for r in good],[i/5 for i in range(34,45)])
            for r in good:
                self.assertAlmostEqual(r['midpoint_s'],r['t']-3.)
                self.assertGreaterEqual(r['decision_s']+1.e-7,r['t']+1.25)
                self.assertEqual(r['model'],mode)
                self.assertEqual(r['mode'],'constant')
                self.assertEqual(set(r['axes']),{'east','north','up'})
                for axis in r['axes'].values():
                    if axis['status']=='bounded':
                        self.assertEqual(axis['sign'],0)
            self.assertEqual(rows[-1]['status'],'end_of_recording')
            self.assertNotIn('axes',rows[-1])

    def test_invalid_option_and_discontinuous_input(self):
        with self.assertRaises(ValueError):
            list(stream(inputs(),ArrivalQueue(),'A',model='other'))
        data = inputs()
        for e in data:
            if e['kind']=='report' and e['data']['t']>=2.:
                e['data']['h'] += 25.
        rows = list(stream(data,ArrivalQueue(),'A'))
        self.assertTrue(any(r['status']=='inconsistent' for r in rows))
        self.assertTrue(all(not r.get('axes') for r in rows if r['status']=='inconsistent'))
