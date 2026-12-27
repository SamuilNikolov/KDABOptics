import unittest

import numpy as np

from .phase import check,features,evidence,load
from .phase_results import policies
from .phase_trials import intervals,extend,COLUMNS,WIDTH,design
from .position_stream import tape
from .receipt_switch_stream import replay,Switched


class PhaseTests(unittest.TestCase):
    def test_stable_phase_renewal_and_reset(self):
        dt = np.zeros((4,31))
        dt[:,:19] = .5
        dt[1,9] += .25
        dt[2,9] += .5
        dt[3,:19] += .03
        x = features(dt)
        self.assertLess(x[0,0],0.)
        self.assertGreater(x[1,0],5.)
        self.assertLess(x[2,0],0.)
        self.assertGreater(x[3,1],10.)
        self.assertLess(x[3,0],0.)
        np.testing.assert_allclose(features(dt[1:2]),x[1:2])

    def test_missing_and_corrupt(self):
        dt = np.zeros((2,31))
        dt[1,:6] = .5
        for v in evidence(features(dt),load()['model']).values():
            self.assertTrue(np.isneginf(v).all())
        for bad in (np.ones((2,31)),np.ones((2,32)),np.full((2,31),np.nan),-dt):
            with self.assertRaises(ValueError):
                features(bad)
        dt[1,2] = 0.
        with self.assertRaises(ValueError):
            features(dt)
        with self.assertRaises(ValueError):
            check(dict(load(),version=0))

    def test_prefix_audit(self):
        now = 10.
        times = [(i*.5+.01,i*.5) for i in range(20)]
        history = times+[(11.,9.75),(12.,11.)]
        old,gaps = intervals(history,now)
        np.testing.assert_array_equal(gaps,intervals(times,now)[1])
        np.testing.assert_array_equal(gaps,intervals([(a+700.,t+700.) for a,t in history],710.)[1])
        x = np.zeros((1,len(COLUMNS)),dtype='<f4')
        x[0,2] = 4.
        x[0,6:] = old
        selected = {1:(9.,9.94)}
        a = next(extend([x],selected,history,6.))
        np.testing.assert_array_equal(a[0,len(COLUMNS):],gaps)
        x[0,6] = 123.
        with self.assertRaises(ValueError):
            list(extend([x],selected,history,6.))
        with self.assertRaises(ValueError):
            list(extend([x],{**selected,2:(9.,9.940000001)},history,6.))

    def test_metadata_independence_and_online_parity(self):
        spec = load()
        x = np.zeros((2,WIDTH),dtype='<f4')
        x[:,3:6] = [20.,35.,40.]
        for i,d in enumerate((0.,.25)):
            t = np.arange(20)*.5
            t[10:] += d
            history = [(v+.001,v) for v in t]
            stats,gaps = intervals(history,11.)
            x[i,6:len(COLUMNS)],x[i,len(COLUMNS):] = stats,gaps
            a = Switched(spec,'reset','both','phase')
            a.receipts.extend(history)
            self.assertEqual(a.level(11.)>spec['cuts']['reset'],bool(i))
        bank = policies(x,spec)
        self.assertEqual(bank['reset_both'].tolist(),[20.,35.])
        x[:,:3] += 999
        for k,v in policies(x,spec).items():
            np.testing.assert_array_equal(v,bank[k])

    def test_offline_stream(self):
        data = list(tape('diamond','cancellation'))
        for rule in ('reset','learned','outlier'):
            def run(events):
                return replay(events,'DEMO',load(),rule,'both','phase')
            out = run(data)
            self.assertIsNotNone(out)
            self.assertEqual(out,run([e for e in data if e['arrival_s']<=out['emitted_s']]))
            self.assertIsNone(run([e for e in data if e['kind']!='frame']))

    def test_disjoint_blocks(self):
        self.assertEqual(len(set(design('test',s) for s in range(814008,814020))),12)
        with self.assertRaises(ValueError):
            design('dev',814008)
