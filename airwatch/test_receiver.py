import json
import unittest

from .receiver import Receiver
from .source_health import Watch
from .test_rate_stream import inputs
from .test_source_health import image,packet,tick
from .unified_stream import stream,ArrivalQueue


def values(output,key):
    return [r for row in output for r in row.get(key,())]


class ReceiverTests(unittest.TestCase):
    def test_equivalence_and_tick_delivery(self):
        data = inputs()+[tick(11.)]
        output = list(Receiver('A').run(data))
        json.dumps(output,allow_nan=False)
        base = list(stream(data,ArrivalQueue(),'A'))
        for field in ('reports','velocity','height'):
            a,b = values(output,field),values(base,field)
            self.assertEqual(len(a),50)
            for left,right in zip(a,b,strict=True):
                if right.get('status')=='end_of_recording':
                    self.assertEqual(left['status'],'camera_timeout')
                else:
                    self.assertEqual(left,right)
        status = [r for r in output if r['kind']=='source_health']
        for x,y in zip(status,Watch('A').follow(data),strict=True):
            self.assertEqual({k:x[k] for k in y},y)

    def test_long_blackout_is_bounded_and_restarts_history(self):
        data = [e for e in inputs() if e['arrival_s']<4.]
        data.extend(packet(i/5) for i in range(20,820))
        data.extend([tick(164.),packet(164.),image(164.),tick(165.)])
        output = list(Receiver('A').run(data))
        self.assertEqual(output[-1]['sessions'],2)
        for field in ('reports','velocity','height'):
            rows = values(output,field)
            self.assertEqual([a['t'] for a in rows],[i/5 for i in range(821)])
            self.assertEqual(sum(r.get('status')=='no_exposure' for r in rows),800)
        self.assertIsNone(values(output,'reports')[-1]['link_sequence'])
        self.assertTrue(any(a['status']=='camera_timeout' for a in values(output,'velocity')))

    def test_same_id_needs_new_optical_support(self):
        data = [e for e in inputs() if e['kind']!='frame' or not 4.<=e['data']['t']<5.]
        out = list(Receiver('A').run(data+[tick(11.)]))
        self.assertEqual(out[-1]['sessions'],2)
        self.assertEqual(len(values(out,'reports')),50)
        for key in ('velocity','height'):
            after = [r for r in values(out,key) if r['t']>=5.]
            self.assertEqual(after[0]['status'],'no_link')
            self.assertEqual([r['t'] for r in values(out,key)],[i/5 for i in range(50)])
        self.assertFalse(any(v.get('status')=='estimated' for v in values(out,'height')))

    def test_exact_age_and_final_deadline(self):
        out = list(Receiver('A').run([packet(0.),image(.065),tick(.315),packet(.4)]))
        self.assertEqual(out[-1]['pending_target'],1)
        self.assertEqual(len(values(out,'reports')),1)
        self.assertNotIn('status',values(out,'reports')[0])
        out = list(Receiver('A').run([packet(0.),image(.066),tick(.316)]))
        self.assertEqual(values(out,'reports')[0]['status'],'no_exposure')
        r = Receiver('A')
        self.assertIsNone(list(r.run([]))[0]['decision_s'])
        with self.assertRaises(ValueError):
            list(r.run([]))
