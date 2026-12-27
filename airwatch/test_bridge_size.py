import json
import unittest

import numpy as np

from . import bridge_size as model
from . import bridge_size_check as audit
from . import bridge_size_results as results
from . import bridge_size_stream as streaming
from . import bridge_size_pairs as paired
from .test_relative_clock import track


class SizeStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = model.detectors()
        cls.spec = model.validate(json.loads(model.MODEL.read_text()))

    def test_split_and_paired_assignment(self):
        study = model.study
        train,test = study.clips('train'),study.clips('test')
        self.assertFalse(set(train)&set(test))
        for seed in (869004,869005,869006,869007):
            for name in test:
                a = study.design('held',seed,name)
                b = study.design('large',seed,name)
                self.assertTrue(10.<=a[0]<=120. and 125.<=b[0]<=180.)
                self.assertEqual(a[1:],b[1:])
        with self.assertRaises(ValueError):
            study.design('fit',869004,test[0])
        with self.assertRaises(ValueError):
            study.design('cal',867000,train[0])

    def test_invalid_spec(self):
        spec = json.loads(model.MODEL.read_text())
        spec['calibration']['guard']['cuts']['midpoint']['scaled'] = -1.
        with self.assertRaises(ValueError):
            model.validate(spec)
        with self.assertRaises(ValueError):
            streaming.First('other')
        with self.assertRaises(ValueError):
            streaming.First(band='bad')

    def test_demo(self):
        def run(d,delay,policy='expanded'):
            return list(streaming.Replay('DEMO',policy).run(streaming.previous.demo(d,delay)))
        self.assertFalse(run(0.,2.6))
        self.assertFalse(run(-110.,.8))
        result, = run(-110.,1.8)
        self.assertEqual(result['band'],'envelope')
        self.assertEqual(result['direction'],'behind' if result['interval_m'][1]< -10. else 'unresolved')
        self.assertAlmostEqual(result['comparison_s'],8.2)
        self.assertLess(result['comparison_s'],result['decision_s'])
        lo,hi = result['interval_m']
        self.assertLess(lo,-110.)
        self.assertGreater(hi,-110.)
        self.assertEqual(len(result['alternatives_m']),8)
        self.assertEqual(run(0.,2.6,'standard')[0]['direction'],'unresolved')
        self.assertIsNone(run(110.,.8)[0]['interval_m'])

    def test_no_future_rows(self):
        x,_ = track(shift=-120.,delay=1.9)
        def values(x):
            ds = None,x,None,np.array([len(x)])
            f = dict(model.extract(ds,self.models))['expanded']
            return f,model.estimates(f,self.spec['fit']['expanded'])[0]
        f,p = values(x[:5])
        self.assertEqual(f['end'].tolist(),[3])
        x[5:,3] -= 500.
        x[:,[2,9]] += 500.
        g,q = values(x)
        np.testing.assert_array_equal(f['end'],g['end'])
        for key in p:
            np.testing.assert_allclose(p[key],q[key],atol=1.e-7)

    def test_invalid_or_new_link(self):
        rule = streaming.First(models=self.models,spec=self.spec)
        x,_ = track()
        rule.push(x[0])
        with self.assertRaises(ValueError):
            rule.push(x[0])
        with self.assertRaises(ValueError):
            rule.push(x[0,:-1])
        rule.push(np.zeros(14))
        self.assertFalse(rule.history)
        x[1,1] = 1.
        self.assertIsNone(rule.push(x[1]))

    def test_reference_indices_and_stream(self):
        x = np.concatenate([track(shift=d,delay=t)[0] for t in (.3,1.2,2.3)
                            for d in (0.,90.,-110.)])
        ds = None,x,None,np.full(9,8)
        out = list(audit.verify(ds,self.models,self.spec))
        self.assertEqual(len(out),3)
        self.assertTrue(all(k['max_delta_m']<1.e-5 for k in out))

    def test_projected_stays_inside(self):
        x,_ = track(shift=-120.,delay=1.9)
        for policy,f in model.extract((None,x,None,np.array([len(x)])),self.models):
            p,width = model.estimates(f,self.spec['fit'][policy])
            self.assertEqual(tuple(p),model.METHODS)
            self.assertTrue(np.all(p['projected']>=f['level']))
            self.assertTrue(np.all(p['projected']<=f['edge']))
            c = self.spec['calibration'][policy]
            a,b = model.envelope(f,p['projected'],width,c)
            for band,lo,hi in model.intervals(f,'projected',p['projected'],width,c):
                self.assertTrue((lo<=p['projected']).all() and (p['projected']<=hi).all())
                if band in ('physical','group'):
                    self.assertTrue((a<=lo).all() and (b>=hi).all())

    def test_failed_association_must_include_zero(self):
        f = dict(index=np.array([2,5]),issued=np.zeros(30,bool))
        t = dict(y=np.array([-30.,-30.]),verified=np.array([True,False]),
                 low=np.array([-30.,-30.]),high=np.array([-30.,0.]))
        status = results.flags(f,t)
        r = results.coverage(f,t,status,t['y'],t['y']-5.,t['y']+5.)
        self.assertEqual((r['covered'],r['wrong'],r['supported5']),(1,1,1))

    def test_matched_saturation(self):
        x = np.arange(10)
        c = dict(a=x,b=x,index=3240*x,n_a=15,n_b=19,actual=np.full(10,60.),shared=11)
        d = paired.contrast(c,np.full(10,-100.),np.full(10,-130.))
        self.assertEqual(d['response_pct'],50.)
        self.assertEqual(d['mae_m'],30.)
