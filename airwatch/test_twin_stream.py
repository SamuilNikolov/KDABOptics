import unittest

from .twin_stream import Dual,demo,review


class TwinStreamTests(unittest.TestCase):
    def test_demo_independent_and_copy(self):
        def results(case,echo):
            return list(review(Dual('DEMO'),demo('diamond',case,echo)))
        self.assertEqual(results('hidden',False),[])
        self.assertAlmostEqual(results('hidden',True)[0]['along_m'],-18.51,places=2)
        self.assertEqual(results('cancellation',True),[])
        self.assertAlmostEqual(results('cancellation',False)[0]['along_m'],25.69,places=2)
        self.assertAlmostEqual(results('combined',False)[0]['along_m'],-24.30,places=2)

    def test_prefix_and_camera_requirement(self):
        data = demo('diamond','combined')
        out = list(review(Dual('DEMO'),data))
        self.assertEqual([r['horizon_s'] for r in out],[0.,1.5,3.5])
        prefix = [e for e in data if e['arrival_s']<=out[0]['emitted_s']]
        self.assertEqual(list(review(Dual('DEMO'),prefix)),out[:1])
        self.assertEqual(list(review(Dual('DEMO'),[e for e in data if e['kind']!='frame'])),[])

    def test_held_reports_require_a_release_event(self):
        a = Dual('DEMO','short')
        data = dict(id='DEMO',t=2.,position_t=1.9,position_token=5)
        e = dict(kind='report',arrival_s=2.1,data=data)
        self.assertEqual(list(a.run([e])),[])
        self.assertEqual(len(a.pending),1)
        receipt = dict(kind='position_receipt',arrival_s=2.4,
                       data=dict(id='DEMO',capture_s=1.7,position_token=5,receiver='b'))
        r,tick = a.run([receipt,dict(kind='tick',arrival_s=2.6)])
        self.assertEqual(tick['kind'],'tick')
        self.assertEqual(r['arrival_s'],2.6)
        self.assertEqual(r['timing']['eligible_s'],2.55)
        self.assertEqual(r['data']['position_t'],1.7)
        self.assertNotIn('position_token',r['data'])
        repeat = dict(e,data=dict(data,t=3.),arrival_s=3.6)
        self.assertEqual(list(a.run([repeat])),[])
        self.assertEqual(a.log['repeated_token'],1)

    def test_input_validation(self):
        a = Dual('DEMO')
        for data in [dict(id='DEMO',t=1.,position_t=.8),
                     dict(id='DEMO',t=1.,position_t=.8,position_token=True)]:
            with self.assertRaises(ValueError):
                list(a.run([dict(kind='report',arrival_s=1.1,data=data)]))
        with self.assertRaises(ValueError):
            list(a.run([dict(kind='position_receipt',arrival_s=1.1,
                             data=dict(id='DEMO',receiver='c',capture_s=.1,position_token=0))]))
