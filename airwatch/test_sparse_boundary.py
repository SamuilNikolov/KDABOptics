from dataclasses import replace
import unittest

from .freshness import Fix,Camera
from .sparse_boundary import boundary,reader,BoundaryCheck
from .sparse_demo import events,summary
from .sparse_support import projection
from .test_freshness import frame,report,stream


class BoundaryTests(unittest.TestCase):
    def test_hidden_histories_identical(self):
        self.assertEqual(events('stale'),events('shift'))
        self.assertEqual(summary('stale')['interval_m'],[-55.,5.])
        self.assertFalse(summary('shift')['camera_supported'])
        self.assertFalse(summary('timed_stale')['velocity_indication'])
        self.assertEqual(summary('timed_shift')['interval_m'],[-30.,-20.])
        self.assertTrue(summary('timed_shift')['camera_supported'])

    def test_endpoint_extremes(self):
        a = Fix(1.,1.1,(0.,0.,0.),.1,(50.,0.,0.))
        b = Fix(2.,2.3,(75.,0.,0.),.2,a.speed)
        m = dict(axis_enu=(1.,0.,0.),estimate_m=25.)
        self.assertAlmostEqual(boundary(a,b,m),75.-55*1.1)
        self.assertAlmostEqual(boundary(a,b,dict(m,estimate_m=-25.)),45*.8-75.)
        self.assertIsNone(boundary(a,replace(b,uncertainty=1.),m))

    def test_weak_or_missing_projection(self):
        c = Camera()
        c.add(frame(0),0.)
        key = (1,0,(0.,0.,0.))
        f = Fix(0.,.01,(0.,1000.,0.),0.,(0.,50.,0.))
        self.assertIsNone(projection(c,key,f))
        self.assertIsNone(projection(c,key,replace(f,speed=None)))
        self.assertIsNone(projection(c,key,replace(f,speed=(40.,0.,0.),uncertainty=.2)))

    def test_interrupted_anchor(self):
        samples = [report(i,30*i+(40 if i>1 else 0),velocity_enu_mps=[30.,0.,0.]) for i in (1,2)]
        x = list(reader('A').run(stream(samples)))
        self.assertEqual(x[-1]['status'],'insufficient_history')
        self.assertFalse(x[-1]['direction_checks'])

    def test_only_third_fix_can_supply_joint(self):
        rows = list(reader('DEMO').run(events('timed_shift')))
        checks = {c['count']:c for r in rows for c in r['direction_checks'] if c['start_s']==5.}
        self.assertEqual(set(checks),{2,3,4})
        self.assertEqual([n for n,r in checks.items() if r['joint']],[3])
        self.assertTrue(all(c['abrupt'] for c in checks.values()))

    def test_rejected_after_camera_reset(self):
        tape = events('timed_shift')
        for e in tape:
            if e['kind']=='frame' and e['data']['t']>=6.5:
                e['data']['epoch'] = 99
        self.assertFalse(any(c['joint'] for r in reader('DEMO').run(tape) for c in r['direction_checks']))
