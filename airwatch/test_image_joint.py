import copy
import json
import unittest

import numpy as np

from . import image_joint as joint
from . import image_joint_results as report
from . import image_joint_stream as stream
from .test_image_sparse import fixture


class JointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.early,cls.late = joint.networks()
        cls.models = joint.model.band.load_models()
        cls.spec = joint.validate(json.loads(joint.MODEL.read_text()))

    def test_split(self):
        p = report.repeat
        role,start,n = p.SPLITS[p.JOINT]
        self.assertEqual((role,start,n),('test',joint.SALT,120))
        for key,(_,i,r) in {**p.SPLITS,**p.study.SETS}.items():
            if key!=p.JOINT:
                self.assertTrue(start+n<=i or i+r<=start)

    def test_screen_matches_unadjusted(self):
        ds = fixture()
        tags = joint.model.band.sparse.channel(ds,'loss')
        calls = joint.model.collect(ds,tags,self.models)
        self.assertTrue(calls[1]['available'][0])
        logits = [joint.scores(a,self.early,self.late) for a in calls]
        for mode,baseline in [('immediate','direct'),('separate','rescue')]:
            for budget in joint.BUDGETS:
                actual,_ = report.outcome(calls,logits,self.early,self.late,self.spec,
                                          'original',budget,mode)
                expected,_ = report.report.outcome(calls,self.early,self.late,budget,baseline)
                np.testing.assert_equal(actual,expected)

    def test_count_once_across_conditions(self):
        x = np.zeros(1000)
        x[:2] = [6.,5.]
        y = np.full(1000,-np.inf)
        y[0] = 7.
        v = {c:(x,y,x<0.) for c in joint.SUITES['expanded']}
        y2 = y.copy()
        y2[2] = 9.
        v['age30'] = (x,y2,x<0.)
        spec = dict(cuts=dict(network=dict(strict=0.,wide=0.)))
        cuts = joint.calibrate(v,spec,spec)
        self.assertEqual(cuts['original']['strict']['joint'],dict(count=1,cut=5.))
        self.assertEqual(cuts['expanded']['strict']['joint'],dict(count=1,cut=7.))
        self.assertEqual(cuts['expanded']['strict']['separate']['count'],3)

    def test_no_future_use_and_strict_ties(self):
        a = np.array([3.,2.,2.,-np.inf])
        b = np.array([4.,2.,4.,-np.inf])
        now,late = joint.select((a,b),2.)
        np.testing.assert_equal(now,[True,False,False,False])
        np.testing.assert_equal(late,[False,False,True,False])
        np.testing.assert_equal(now,joint.select((a,-b),2.)[0])

    def test_negative_and_penalty(self):
        x = (np.zeros(2),np.ones(2),np.array([True,False]))
        spec = dict(cuts=dict(network=dict(strict=0.)))
        for key,expected in [('negative',[1,0]),('penalty',[0,0]),('joint',[1,1])]:
            pair = joint.margins(x,spec,spec,'strict',key)
            np.testing.assert_equal(joint.select(pair,0.)[1],expected)

    def test_calibration_integrity(self):
        for k,v in [('count',9),('count',1.5),('cut',np.nan)]:
            spec = copy.deepcopy(self.spec)
            spec['cuts']['expanded']['strict']['joint'][k] = v
            with self.assertRaises(ValueError):
                joint.validate(spec)

    def test_union(self):
        v = {'a':np.array([True,True,False]),'b':np.array([False,True,False])}
        np.testing.assert_equal(report.union(v,['a','b']),[True,True,False])
        v['b'] = v['b'][:1]
        with self.assertRaises(ValueError):
            report.union(v,['a','b'])

    def test_stream(self):
        for mode in joint.METHODS:
            s = stream.verify(fixture(),self.models,self.early,self.late,self.spec,
                              'mix05','expanded','strict',mode)
            self.assertLess(s['max_error_m'],1.e-6)

    def test_ordered_followup(self):
        spec = copy.deepcopy(self.spec)
        spec['cuts']['expanded']['strict']['joint']['cut'] = 100.
        reader = stream.Reader(self.models,self.early,self.late,spec)
        for event in stream.replay.demo.demo(-100.,0.):
            if 'arrival' in event:
                reader.frame(**event)
            else:
                reader.report(**event)
        self.assertEqual(reader.finish()['status'],'indeterminate')
        self.assertAlmostEqual(reader.finish()['wait_s'],1.)
