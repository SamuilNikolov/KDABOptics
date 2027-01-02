"""Reconcile both timing comparisons with public counts without dependencies."""
import csv
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]/'docs/metrics'


def load(stem):
    with (ROOT/(stem+'.csv')).open(encoding='utf8') as f:
        return list(csv.DictReader(f))


class PublishedTimeComparison(unittest.TestCase):
    def setUp(self):
        timing = load('projection_true_time')
        ages = load('projection_true_time_age')
        self.rules = {(x['axis'], x['shift_m'], x['clock']): x for x in timing}
        self.age = {(x['axis'], x['shift_m'], x['scope']): x for x in ages}
        self.assertEqual((len(timing), len(self.rules), len(ages), len(self.age)), (10, 10, 9, 9))

    def check_pair(self, row, prefix):
        n, a, b, gain, loss = [int(row[prefix+'_'+key]) for key in ('n', 'before', 'after', 'gain', 'loss')]
        self.assertEqual(a+gain, b+loss)
        self.assertLessEqual(a+gain, n)
        self.assertTrue(0 <= loss <= a and 0 <= gain <= b)
        return b-a

    def test_rule_changes(self):
        base = {(x['axis'], x['shift_m'], x['clock']): x for x in load('report_projection')
                if x['profile'] == 'guarded'}
        for key, row in self.rules.items():
            ref = base[key]
            self.assertEqual(row['scheduled'], ref['windows'])
            self.assertEqual(row['estimated_eligible'], ref['matched'])
            self.assertEqual(row['estimated_warned'], ref['warnings'])
            self.assertEqual(row['estimated_event'], ref['gained_alerts' if key[0]!='control' else 'warnings'])
            self.assertEqual(sum(int(row[k]) for k in ('neither', 'estimated_only', 'exact_only',
                                                       'different_reports', 'common_n')), int(row['scheduled']))
            self.check_pair(row, 'common')
            self.assertLessEqual(sum(int(row[k]) for k in ('fixed_frames', 'common_gain', 'common_loss')),
                                 int(row['common_n']))
            for name, pos in [('estimated', 'before'), ('exact', 'after')]:
                self.assertEqual(int(row[name+'_eligible']), int(row['common_n'])+
                                 int(row[name+'_only'])+int(row['different_reports']))
                self.assertEqual(row[name+'_scored'], row[name+'_eligible'])
                self.assertEqual(int(row[name+'_event']), int(row['common_'+pos])+int(row[name+'_outside']))
                self.assertLessEqual(int(row[name+'_event']), int(row[name+'_warned']))
            if key[0] != 'control':
                self.check_pair(row, 'quiet')
                c = self.rules['control', '0', key[2]]
                self.assertEqual(int(row['quiet_n']), int(c['common_n'])-int(c['common_before'])-int(c['common_gain']))
                for field in ('before', 'after', 'gain', 'loss'):
                    self.assertLessEqual(int(row['quiet_'+field]), int(row['common_'+field]))

    def test_joint_age_changes(self):
        for (axis, m, scope), row in self.age.items():
            self.assertEqual(row['estimated_n'], row['exact_n'])
            delta = self.check_pair(row, 'exact')-self.check_pair(row, 'estimated')
            self.assertAlmostEqual(100*delta/int(row['estimated_n']), float(row['pooled_pp']), places=6)
            self.assertEqual(sum(int(row[k]) for k in ('lower', 'tied', 'higher')), int(row['passages']))
            self.assertLessEqual(float(row['omit_low_pp']), float(row['equal_pp']))
            self.assertLessEqual(float(row['equal_pp']), float(row['omit_high_pp']))
            if scope == 'quiet':
                self.assertLessEqual(int(row['estimated_n']), int(self.age[axis, m, 'matched']['estimated_n']))
            for mode, step in [('shared', 'before'), ('late100', 'after')]:
                pair = self.rules[axis, m, mode]
                p = 'common' if scope == 'matched' else 'quiet'
                outside = int(pair[p+'_n'])-int(row['estimated_n'])
                for method, q in [('estimated', 'before'), ('exact', 'after')]:
                    omitted = int(pair[p+'_'+q])-int(row[method+'_'+step])
                    self.assertTrue(0 <= omitted <= outside)
