import unittest

import numpy as np

from .paced_clocks import Q,checked,evaluate,timestamps,windows


class PacedClocks(unittest.TestCase):
    def test_released_summaries(self):
        from .check_paced import check
        self.assertEqual(check(),216)

    def test_matching_requires_common_keys(self):
        from .paced_transitions import matched,summarize
        with self.assertRaises(ValueError):
            matched({1:True},{2:True})
        ok=dict(reason='supported',along_m=-20.,speed_mps=3.,height_m=.4)
        missing=dict(reason='unprocessed')
        good=dict(plus40='ahead',minus40='behind')
        absent=dict(plus40='missing',minus40='missing')
        counts=summarize([(ok,ok),(ok,missing)],[(absent,good)])
        self.assertEqual(counts['positions_lost'],1)
        self.assertEqual(counts['plus40_gained'],1)
        self.assertEqual(counts['before_along_m'],20.)

    def data(self):
        t=np.array([[2.,3.,4.,5.,6.,10.,11.,12.,13.,14.]])
        return t,np.ones_like(t,bool),np.full_like(t,60.),np.zeros_like(t)

    def example(self,age=0.,shift=0):
        t,use,speed,delta=self.data()
        spans,delay=windows(t,use,speed,delta,age-.07,age+.07,t+.45)
        return next(evaluate(spans,delay,[False],shift))

    def test_backlog_moves_position_without_changing_readiness(self):
        a=self.example()
        b=self.example(.6)
        self.assertEqual((a[4],b[4]),('inside','ahead'))
        self.assertAlmostEqual(b[2]-a[2],36.)
        self.assertAlmostEqual(a[6],2.45)
        self.assertEqual(a[6],b[6])
        self.assertIsNone(a[-1])
        self.assertEqual(self.example(.6,-40)[4],'inside')
        self.assertEqual(self.example(.6,40)[4],'ahead')

    def test_later_reports_do_not_change_initial_result(self):
        t,use,speed,delta=self.data()
        delta[0,5:]=[55.,55.,-10.,-10.,-10.]
        result=windows(t,use,speed,delta,0.,0.,t)
        row=next(evaluate(*result,[False],0))
        self.assertEqual(row[4:9],('inside','ahead',2.,2.,'ahead'))

    def test_lost_report_delays_first_comparison(self):
        t,use,speed,delta=self.data()
        use[0,5]=False
        spans,delay=windows(t,use,speed,delta,0.,0.,t)
        self.assertEqual(next(evaluate(spans,delay,[False],40))[6],3.)
        self.assertEqual(next(evaluate(spans,delay,[True],40))[4],'unsupported')
        use[0,6:8]=False
        spans,delay=windows(t,use,speed,delta,0.,0.,t)
        self.assertEqual(next(evaluate(spans,delay,[False],40))[4],'missing')

    def test_noncausal_delivery(self):
        t,use,speed,delta=self.data()
        ready=t.copy()
        ready[0,6]=15.
        with self.assertRaises(ValueError):
            windows(t,use,speed,delta,0.,0.,ready)

    def test_timestamp_basis_and_missing_case(self):
        q=np.array([[0,10,11]])
        offsets=timestamps(q,Q+.6,Q+.7)
        np.testing.assert_allclose(offsets['exposure'],0.)
        np.testing.assert_allclose(offsets['completion'],.7)
        with self.assertRaises(ValueError):
            timestamps(q,Q+.2,Q+.1)
        with self.assertRaises(ValueError):
            timestamps(q,Q-.1,Q+.1)

    def test_interval_reconstruction(self):
        row=self.example(0.,-40)
        check=(0,-4.2,4.2,'inside','behind','ahead')
        checked([row],[check],-40)
        with self.assertRaises(ValueError):
            checked([row],[(0,-4.2,4.7,'inside','behind','ahead')],-40)
