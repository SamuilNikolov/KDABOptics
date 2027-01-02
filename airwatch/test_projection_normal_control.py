"""Control selection, conditional measurement accuracy and coverage on a fixed schedule."""
from collections import Counter
from fractions import Fraction
from itertools import product
from pathlib import Path
import unittest

from . import projection_normal_control as p


def table(*cells):
    return '| '+' | '.join(f'{v:,}' if type(v) is int else str(v) for v in cells)+' |'


def fmt(x):
    return p.display(x).replace('-', '−')


class PairedControl(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = p.read(p.TABLE)
        cls.total, cls.groups = p.summarize(cls.rows)
        cls.doc = (Path(__file__).resolve().parents[1]/'docs/PROJECTION_NORMAL_CONTROL.md').read_text(encoding='utf8')

    def test_decision_depends_only_on_prefix(self):
        for j in range(3):
            for states in product(('X', 'S', 'Q', 'W'), repeat=j):
                prefix = ''.join(states)
                for end in ('Q', 'W'):
                    keep = 'W' not in prefix+end
                    complete = set(prefix+end) == {'Q'}
                    for values in product(('XX', 'SS', 'QQ', 'QW', 'WQ', 'WW'), repeat=2-j):
                        c = prefix+end+''.join(v[0] for v in values)
                        d = prefix.replace('W', 'Q')+'W'+''.join(v[1] for v in values)
                        t, order, coverage = p.classify(c, d)
                        self.assertEqual(int(t), 6+4*j)
                        retained = p.samples(order, coverage)
                        self.assertIn('all', retained)
                        self.assertEqual('before' in retained, keep)
                        self.assertEqual('observed' in retained, complete)
        for c, d in [('XQW', 'SQW'), ('QSQ', 'QWQ'), ('QXQ', 'QXQ'), ('ZZZ', 'WWQ')]:
            with self.assertRaises(ValueError):
                p.classify(c, d)

    def test_schedules(self):
        self.assertEqual((len(self.groups), len(self.rows)), (9, 321))
        for arm, c in self.total.items():
            early, same, late, none = (c[k] for k in p.schedule.ORDER)
            self.assertEqual((c['scheduled'], c['unusable']), (5280, 1441))
            self.assertIn(table(arm.title(), c['quiet'], early, same, late, none, c['all'],
                                c['before']-c['observed']), self.doc)
            self.assertEqual(c['before'], late+none)
            self.assertEqual(c['all']-c['before'], early+same)
            self.assertEqual(c['all', 'report', 'tail'], 96)
            self.assertEqual(c['before', 'report', 'within'], c['before'])
            self.assertEqual(c['all']-c['before']-96, c['all','report','within']-c['before'])
            self.assertEqual(c['before', 'shift', 'tail'], 0)
        self.assertEqual({r['order'] for r in self.rows if abs(int(r['report_error'])) > 1}, {'same'})

    def test_counts_and_omissions(self):
        for arm, c in self.total.items():
            for target in p.TARGETS:
                name = target+'_error'
                for rule, label in zip(p.RULES, ('All', 'Before', 'Observed'), strict=True):
                    n, k, tail, a, b, lost, change = p.metrics(c, rule, target)
                    self.assertIn(table(arm.title(), label, n, k, tail, fmt(a), fmt(b), lost), self.doc)
                    if rule == 'all':
                        self.assertEqual((lost, change), (0, 0))
                        continue
                    # Independent sums over rows excluded by order and by missing coverage.
                    excluded = Counter()
                    for r in self.rows:
                        if r['stream'] == arm and abs(int(r[name])) <= 1 and (
                                r['order'] in ('same', 'earlier') or rule == 'observed' and r['prefix'] == 'gap'):
                            excluded[int(r['row'])] += int(r['encounters'])
                    self.assertEqual(lost, excluded.total())
                    self.assertEqual(change, b-p.metrics(c, 'all', target)[4])
                    omit = [Fraction(100*(excluded[i]-lost), c['scheduled']-g[arm]['scheduled'])
                            for i, g in enumerate(self.groups, 1)]
                    lo, hi = p.omission_range(self.groups, arm, rule, target)
                    self.assertEqual((lo, hi), (min(omit), max(omit)))
                    self.assertIn(table(arm.title(), target.title(), label, fmt(change),
                                        fmt(lo)+' to '+fmt(hi)), self.doc)

    def test_undefined_and_empty_samples(self):
        empty = p.metrics(Counter(scheduled=10), 'before', 'report')
        self.assertIsNone(empty[3])
        self.assertEqual(empty[4], 0)
        self.assertEqual(p.display(None), 'undefined')
        self.assertIsNone(p.metrics(Counter(), 'observed', 'shift')[4])

    def test_reject_inconsistent_margins(self):
        first, *rest = self.rows
        for changes in (dict(row='0'), dict(encounters='0'), dict(order='same'), dict(prefix='gap'),
                        dict(shift_error='0'), dict(report_error='2'), dict(stream='left'), dict(first='14')):
            self.assertNotEqual(first, first | changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                p.summarize([first | changes, *rest])
        for bad in [rest, [first]+self.rows]:
            with self.assertRaises(ValueError):
                p.summarize(bad)
