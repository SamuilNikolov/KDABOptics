import copy
import json
import unittest

import numpy as np

from . import image_confirm as model
from . import image_confirm_results as report
from . import image_confirm_stream as replay
from . import image_timing_results as original
from .test_image_sparse import fixture


class ConfirmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = model.band.load_models()
        cls.early = model.timing.validate(json.loads(model.timing.MODEL.read_text()))
        cls.late = model.validate(json.loads(model.MODEL.read_text()))

    def test_separate_panel(self):
        p = model.timing.defense.repeat
        role,start,n = p.SPLITS[p.CONFIRM]
        self.assertEqual((role,n%40),('test',0))
        for k,(_,i,b) in {**p.SPLITS,**p.study.SETS}.items():
            if k!=p.CONFIRM:
                self.assertTrue(start+n<=i or i+b<=start)

    def test_validate(self):
        for key in ('max_wait','net','cuts'):
            spec = copy.deepcopy(self.late)
            if key=='max_wait':
                spec[key] = 10.
            elif key=='net':
                spec['weights'][key][0][0][1] = np.nan
            else:
                spec[key]['linear']['strict'] = -np.inf
            with self.assertRaises(ValueError):
                model.validate(spec)

    def test_original_decision(self):
        ds = fixture()
        tags = model.band.sparse.channel(ds,'loss')
        calls = model.collect(ds,tags,self.models)
        old = model.timing.candidates(ds,tags,self.models)
        full = model.timing.defense.validate(json.loads(model.timing.defense.MODEL.read_text()))
        ref = original.outcomes(old,self.early,full)
        for budget in ('strict','wide'):
            direct,_ = report.outcome(calls,self.early,self.late,budget,'direct')
            np.testing.assert_equal(direct,ref['network',budget])
            for a in calls:
                first,_ = report.select(a,self.early,self.late,budget,'direct')
                for key in ('rescue','reserve'):
                    accepted,late = report.select(a,self.early,self.late,budget,key)
                    np.testing.assert_equal(first,accepted)
                    self.assertFalse((accepted&late).any())

    def test_first_estimate_is_frozen(self):
        ds = fixture()
        tags = model.band.sparse.channel(ds,'loss')
        before = model.collect(ds,tags,self.models)
        self.assertTrue(before[1]['available'][0])
        ds[3][8:,2] += 20.
        after = model.collect(ds,tags,self.models)
        for a,b in zip(before,after,strict=True):
            for k in ('issued','time','point','x'):
                np.testing.assert_equal(a[k],b[k])
        self.assertFalse(np.array_equal(before[1]['extra'],after[1]['extra']))

    def test_no_retry_after_first_tag(self):
        ds = fixture()
        tags = model.band.sparse.channel(ds,'loss')
        for j in (0.,tags[7],tags[7]+.05):
            modified = tags.copy()
            modified[8] = j
            arm = model.collect(ds,modified,self.models)[1]
            self.assertFalse(arm['available'][0])
        tags[8:] = np.nan
        self.assertFalse(model.collect(ds,tags,self.models)[1]['available'][0])

    def test_no_uses_of_truth(self):
        ds = fixture()
        tags = model.band.sparse.channel(ds,'loss')
        before = model.collect(ds,tags,self.models)
        ds[2][:,6] = 0.
        ds[2][:,5] = 15.
        ds[3][:,8:16] = 555.
        after = model.collect(ds,tags,self.models)
        for a,b in zip(before,after,strict=True):
            for k in ('issued','time','point','x','extra','wait','available'):
                np.testing.assert_equal(a[k],b[k])
            for policy in report.POLICIES:
                np.testing.assert_equal(report.select(a,self.early,self.late,'strict',policy),
                                        report.select(b,self.early,self.late,'strict',policy))

    def test_no_later_match_without_same_track(self):
        ds = fixture()
        tags = model.band.sparse.channel(ds,'loss')
        ds[2][ds[2][:,0]>4.8,5] = 31.
        arms = model.collect(ds,tags,self.models)
        self.assertTrue(arms[1]['issued'][0])
        self.assertFalse(arms[1]['available'][0])

    def test_sequential(self):
        for policy in report.POLICIES:
            stats = replay.verify(fixture(),self.models,self.early,self.late,'clean',policy,'strict')
            self.assertLess(stats['max_error_m'],1.e-6)

    def test_only_emit_after_followup(self):
        for policy,expected in [('repeat','discrepancy'),('rescue','indeterminate')]:
            reader = replay.Reader(self.models,self.early,self.late,policy)
            events = []
            for e in replay.demo.demo(-100.,0.):
                if 'arrival' in e:
                    decision = reader.frame(**e)
                else:
                    decision = reader.report(**e)
                if reader.pending:
                    self.assertIsNone(decision)
                    self.assertIsNone(reader.result)
                if decision:
                    events.append((reader.now,decision.copy()))
            self.assertEqual(len(events),1)
            now,d = events[0]
            self.assertEqual(d,reader.finish())
            self.assertEqual(d['status'],expected)
            self.assertAlmostEqual(d['displacement_m'],-100.)
            self.assertAlmostEqual(d['decision_s'],now)
            self.assertAlmostEqual(d['wait_s'],1.)
            self.assertAlmostEqual(d['release_s']+1.,now)

    def test_unusable_followup_ends_review(self):
        reader = replay.Reader(self.models,self.early,self.late,'repeat')
        for e in replay.demo.demo(-100.,0.):
            if 'arrival' in e:
                reader.frame(**e)
            else:
                if reader.pending:
                    e['sample'] = reader.first['exposure_s']
                reader.report(**e)
        d = reader.finish()
        self.assertEqual(d['status'],'indeterminate')
        self.assertAlmostEqual(d['wait_s'],1.)

    def test_pending_and_timeout(self):
        reader = replay.Reader(self.models,self.early,self.late,'repeat')
        emitted = []
        for e in replay.demo.demo(-70.,0.):
            if 'arrival' in e:
                decision = reader.frame(**e)
            else:
                if e['api']>=8.:
                    e['sample'] = None
                decision = reader.report(**e)
            if decision:
                emitted.append(decision)
        self.assertEqual(len(emitted),1)
        self.assertEqual(emitted[0]['status'],'indeterminate')
        self.assertAlmostEqual(emitted[0]['wait_s'],3.5)
        reader.reset()
        self.assertIsNone(reader.finish())
