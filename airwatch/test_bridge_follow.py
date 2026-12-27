import unittest

import numpy as np

from . import bridge_follow as model
from . import bridge_review_stream as stream
from .test_relative_clock import track


class RevisitTests(unittest.TestCase):
    def setUp(self):
        self.rows,_ = track(15,-160.,2.8)
        self.release = np.arange(15,dtype=float)+.3

    def view(self,horizon=3.5):
        return model.revisit(self.rows,self.release,np.array([15]),np.array([3]),
                             np.array([0]),horizon)

    def test_elapsed_time_only(self):
        a = self.view()
        self.release += 1.e6
        b = self.view()
        self.assertEqual(a['count'][0],3)
        self.assertEqual(a['last'][0],6)
        for key in ('motion','optical','schedule','fused'):
            np.testing.assert_array_equal(model.predictors(a,key),model.predictors(b,key))
        np.testing.assert_allclose(a['values'][0,:3,3],0.,atol=1.e-8)
        np.testing.assert_allclose(a['values'][0,:3,-1],-300.,atol=1.e-8)

    def test_release_boundary_and_missing_link(self):
        self.release[5] = self.release[3]+1.5
        self.assertEqual(self.view(1.5)['count'][0],2)
        self.release[5] += 1.e-5
        self.assertEqual(self.view(1.5)['count'][0],1)
        self.rows[4,0] = 0.
        v = self.view(6.)
        self.assertEqual(v['count'][0],0)
        np.testing.assert_array_equal(model.predictors(v,'fused'),0.)

    def test_reset_gap_and_later_fixes(self):
        a = self.view()
        self.rows[7:,3:6] += 90000.
        np.testing.assert_array_equal(a['values'],self.view()['values'])
        self.rows[6,1] = 1.
        self.assertEqual(self.view(6.)['count'][0],2)
        self.rows[5,2] += 4.
        self.rows[5,9] += 4.
        self.assertEqual(self.view(6.)['count'][0],1)

    def test_episode_fence(self):
        v = model.revisit(self.rows,self.release,np.array([5,10]),
                          np.array([3,5]),np.array([0,1]),6.)
        np.testing.assert_array_equal(v['count'],[1,6])
        with self.assertRaises(ValueError):
            model.revisit(self.rows,self.release,np.array([5,10]),
                          np.array([5]),np.array([0]),6.)

    def test_optical_ablation(self):
        a = self.view()
        self.rows[4:7,4] += 300.
        b = self.view()
        self.assertFalse(np.array_equal(model.predictors(a,'motion'),model.predictors(b,'motion')))
        self.assertFalse(np.array_equal(model.predictors(a,'optical'),model.predictors(b,'optical')))
        np.testing.assert_array_equal(model.predictors(a,'schedule'),model.predictors(b,'schedule'))
        c = self.view()
        self.rows[4:7,9] += .15
        d = self.view()
        np.testing.assert_array_equal(model.predictors(c,'motion'),model.predictors(d,'motion'))
        self.assertFalse(np.array_equal(model.predictors(c,'optical'),model.predictors(d,'optical')))


class ReviewTests(unittest.TestCase):
    def test_no_backdating(self):
        demo = stream.original.demo(-160.,2.8)
        first,*later = stream.Replay('DEMO').run(demo)
        self.assertEqual(first['direction'],'unresolved')
        self.assertEqual([v['added_fixes'] for v in later],[1,3,6])
        for v in later:
            self.assertEqual(v['comparison_s'],first['comparison_s'])
            self.assertGreaterEqual(v['decision_s'],v['cutoff_s'])
            self.assertAlmostEqual(v['cutoff_s']-first['decision_s'],v['horizon_s'])
        self.assertEqual(later[-1]['direction'],'behind')
        self.assertEqual(later[-1]['estimate_m'],first['candidate_m'])

    def test_absent_updates_preserve_call(self):
        rows,_ = track(12,-200.,2.8)
        review = stream.Review()
        for i,row in enumerate(rows):
            events = review.push(row,100.+i,20.+i)
            if events:
                break
        initial, = events
        self.assertEqual(review.advance(100.+i+1.5),[])
        later = review.advance(100.+i+7.)
        self.assertEqual(len(later),3)
        for r in later:
            self.assertEqual(r['added_fixes'],0)
            self.assertEqual(r['direction'],initial['direction'])
            self.assertEqual(r['estimate_m'],initial['estimate_m'])
            self.assertEqual(r['cutoff'],initial['guard']['cutoff'])
        with self.assertRaises(ValueError):
            review.advance(0.)

    def test_early_end_and_forward(self):
        r = stream.Replay('DEMO')
        first, = (r.run(e for e in stream.original.demo(-160.,2.8) if e['arrival_s']<9.5))
        self.assertEqual(first['kind'],'first_candidate')
        self.assertEqual(len(r.review.pending),3)
        other, = stream.Replay('DEMO').run(stream.original.demo(110.,.8))
        self.assertEqual(other['direction'],'ahead')

    def test_unused_fields_and_no_new_release(self):
        with self.assertRaises(ValueError):
            stream.Review('invalid')
        r = stream.Review()
        self.assertFalse(r.advance(0.))
        with self.assertRaises(ValueError):
            r.push(np.zeros(14),np.nan,0.)
