import json
import unittest

import numpy as np

from . import transient_guard as model
from . import transient_interval as band
from . import transient_results as results
from . import transient_stream as replay
from .test_relative_clock import track


class TransientTests(unittest.TestCase):
    def test_first_after_age_returns(self):
        event, = replay.Replay("DEMO").run(replay.demo(110.))
        self.assertEqual(event['direction'],'ahead')
        self.assertAlmostEqual(event['comparison_s'],10.2)
        self.assertGreater(event['decision_s'],event['comparison_s'])
        lo,hi = event['interval_m']
        self.assertLess(lo,110.)
        self.assertGreater(hi,110.)
        for amount in (0.,25.,-25.):
            self.assertEqual(list(replay.Replay("DEMO").run(replay.demo(amount))),[])

    def test_stream_time_and_reset(self):
        rule = replay.First()
        rows,_ = track()
        self.assertIsNone(rule.push(rows[0]))
        bad = rows[0].copy()
        bad[1] = 0.
        with self.assertRaises(ValueError):
            rule.push(bad)
        bad[0] = 0.
        self.assertIsNone(rule.push(bad))
        self.assertFalse(rule.history)

    def test_profiles(self):
        t = np.array([-1.,0.,1.,1.5,2.5,3.,5.])
        p = model.stress.profiles(t)
        np.testing.assert_equal(p['brief'],[0,1,1,1,0,0,0])
        np.testing.assert_equal(p['repeat'],[0,1,1,0,0,1,0])
        self.assertEqual(len(set(model.cross.CASES)),9)
        self.assertEqual(len(set(band.calibration.CASES)),9)
        with self.assertRaises(ValueError):
            model.split(None,'cross',False)

    def test_sign_specific_maxima(self):
        ns = np.ones(54,int)
        values = np.zeros(54)
        values[[0,1,3,8,27,30]] = (1.,99.,-3.,-90.,-4.,7.)
        np.testing.assert_equal(model.peak(values,ns),[[1.,3.],[7.,4.]])
        self.assertEqual(model.cutoff(np.arange(100.),.02),98.)
        with self.assertRaises(ValueError):
            model.cutoff(np.arange(10.),.01)

    def test_no_confirmation_across_resets(self):
        rows,_ = track()
        rows[5,1] = 1.
        z = np.array([3.,1.,-4.,-5.,-6.,-5.,-7.,9.])
        result = model.persistence(z,rows,np.array([4,4]))
        np.testing.assert_equal(result,[0.,1.,0.,-4.,0.,0.,-5.,0.])

    def test_zero_lookahead(self):
        rows,_ = track(shift=92.)
        spec = model.validate(json.loads(model.MODEL.read_text()))
        old,_ = model.reference()
        def series(rows):
            return list(model.proposals(rows,np.array([len(rows)]),old,spec['net']))
        first = series(rows[:6])
        rows[6:,3] -= 1100.
        rows[:,[2,9]] += 300.
        for (k,x,p),(other,z,v) in zip(first,series(rows),strict=True):
            self.assertEqual(k,other)
            np.testing.assert_allclose(x,z[:6],atol=1.e-6)
            np.testing.assert_allclose(p,v[:6],atol=1.e-6)
        spec['cuts']['direction']['anchor'][0] = -1.
        with self.assertRaises(ValueError):
            model.validate(spec)

    def test_previous_model_parity(self):
        rows,_ = track(shift=110.)
        ns = np.array([len(rows)])
        old = model.api.validate(json.loads(model.api.MODEL.read_text()))
        new = model.validate(json.loads(model.MODEL.read_text()))
        _,_,a,_,p = next(x for x in model.api.streams(rows,ns,old)
                         if x[:2]==('control','tails'))
        _,_,b,q = next(model.streams(rows,ns,new))
        np.testing.assert_equal(a,b)
        np.testing.assert_allclose(p,q,atol=1.e-6)

    def test_interval_direction_and_identity(self):
        spec = dict(cuts=dict(direction=[1.,2.]))
        est = np.array([[30.,40.,50.],[-50.,-40.,-30.]])
        a,b = band.bounds(est,'direction',spec)
        self.assertGreater(b[1]-a[1],b[0]-a[0])
        with self.assertRaises(ValueError):
            band.bounds(est[:,::-1],'raw',spec)
        obs = dict(index=np.array([1,2]),est=est,y=est[:,1],
                   verified=np.array([True,False]),low=est[:,1],high=np.array([40.,0.]))
        out = band.summarize(obs,'raw',spec,np.ones(2,bool))
        self.assertEqual(out['covered'],1)
        self.assertEqual(out['wrong'],1)
        self.assertEqual(out['groups_missed'],1)
        self.assertEqual(band.threshold(np.arange(100.)),90.)

    def test_paired_counts(self):
        v = {k:np.zeros((90,2),bool) for k in ('supported','within5','by6','control')}
        v['control'][2] = True
        v['supported'][0] = True
        row = next(results.contrasts({('a','b'):v},'cross'))
        self.assertEqual(row['control_added'],1)
        self.assertEqual(row['supported_lost'],2)
        self.assertEqual(row['supported_pp'],-10.)
