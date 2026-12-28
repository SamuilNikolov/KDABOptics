import unittest

from .model_pair_report import optics,decision_counts


class PairedReportTests(unittest.TestCase):
    def test_checked_tables(self):
        from .check_model_pair import check
        self.assertEqual(check(),412)

    def make(self,a='supported',b='supported',x='A',y='A',d=1.,e=2.):
        return dict(pair_id=1,trajectory='p',aircraft='A',baseline=a,candidate=b,
                    baseline_type=x,candidate_type=y,baseline_m=d,candidate_m=e,
                    baseline_height_m=.1,candidate_height_m=.3,baseline_speed_mps=.4,
                    candidate_speed_mps=.5)

    def test_effect_on_the_same_epochs(self):
        rows=[self.make(a='missing',e=-100.),self.make(y='B'),
              self.make(x='B',d=-3.),self.make(y=None),self.make(b='unsupported',d=100.)]
        row=optics(rows)
        self.assertEqual((row['shared'],row['shared_calls'],row['improved'],row['lost']),(3,2,1,1))
        self.assertEqual(row['guarded_shared_station_m_mae'],2.)
        self.assertEqual(row['guarded_own_station_m_mae'],26.5)
        self.assertEqual((row['guarded_own_correct'],row['guarded_shared_correct']),(2,1))
        self.assertEqual(row['bundled_own_outside20'],1)

    def test_empty_intersection(self):
        row=optics([self.make(a='missing'),self.make(b='missing')])
        self.assertIsNone(row['guarded_shared_up_m_p95'])
        self.assertEqual((row['shared_calls'],row['shared'],row['neither_position']),(0,0,0))

    def test_control_and_gains(self):
        matrix={('inside','ahead'):2,('missing','ahead'):4,('behind','inside'):3,
                ('unresolved','unresolved'):7,('inside','conflict'):1}
        plus=decision_counts(matrix,40)
        self.assertEqual(plus['scheduled'],17)
        self.assertEqual((plus['guarded_target'],plus['improved'],plus['shared']),(6,2,12))
        zero=decision_counts(matrix,0)
        self.assertEqual((zero['improved'],zero['lost'],zero['neither_target']),(3,2,7))
        minus=decision_counts(matrix,-40)
        self.assertEqual(minus['lost'],3)
        with self.assertRaises(ValueError):
            decision_counts({('unknown','missing'):1},40)
