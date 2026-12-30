"""Verify incomplete histories, exact pairing and public control denominators."""
import csv
from pathlib import Path
import unittest

import numpy as np

from .projection_completeness import sensitivity, summarize
from .projection_support import REASONS, USABLE


class Completeness(unittest.TestCase):
    def test_histories(self):
        lost, gap = REASONS.index('lost_report'), REASONS.index('no_track')
        k = USABLE
        stage = np.array([[[lost, gap, k], [gap, k, k], [k, k, k], [lost, lost, lost]]], 'u1')
        measured = np.array([[[0, 0, 2], [0, 1, 1], [1, 2, 1], [0, 0, 0]]], 'u1')
        reference = np.array([[[0, 0, 1], [0, 1, 2], [2, 1, 1], [0, 0, 0]]], 'u1')
        flag = np.zeros_like(stage)
        flag[0, 0, 2] = 1
        args = ('a', 'b', np.array([1]), np.array([3]), stage, measured, reference, flag)
        d = {(r['support'], r['stage']): r for r in summarize(*args)}
        self.assertEqual(d['partial', 'mixed']['flagged_removed'], 1)
        self.assertEqual(d['partial', 'no_track']['introduced'], 1)
        self.assertEqual(d['complete', 'all']['both'], 1)
        self.assertEqual(d['none', 'all']['neither'], 0)
        self.assertIsNone(d['none', 'all']['reference_pct'])
        self.assertEqual(d['partial', 'all']['measured_gap_pp'], -50.)
        self.assertIsNone(d['partial', 'all']['reference_seed_low_pp'])
        self.assertEqual(d['partial', 'all']['reference_recording_omissions'], 0)
        flag[0, 0, 0] = 1
        with self.assertRaises(ValueError):
            summarize(*args)
        flag[0, 0, 0] = 0
        reference[0, 3, 0] = 1
        with self.assertRaises(ValueError):
            summarize(*args)

    def test_recording_weight(self):
        p = np.array([[1, 1, 1, 0], [1, 0, 0, 0], [0, 0, 0, 0]], bool)
        w = np.array([[1, 1, 1, 0], [0, 1, 1, 1], [1, 1, 1, 1]], bool)
        g = np.array([0, 1, 1])
        r = sensitivity(w, p, ~p, np.arange(3), g)
        self.assertEqual(r['gap_pp'], -12.5)
        self.assertEqual(r['shared_recordings'], 2)
        self.assertEqual(r['equal_recording_pp'], 0.)
        self.assertEqual(r['seed_high_pp'], 100.)
        self.assertEqual(r['seed_low_pp'], -100.)
        self.assertIsNone(sensitivity(w, p & False, ~p, g, g)['gap_pp'])

    def test_public_totals(self):
        root = Path(__file__).resolve().parents[1]/'docs/metrics'

        def table(name):
            with (root/('projection_'+name+'.csv')).open(encoding='utf8') as f:
                return list(csv.DictReader(f))

        rows = table('completeness')
        self.assertEqual(len(rows), 184)
        for parent in table('encounter'):
            if parent['axis'] != 'control':
                continue
            def same(r):
                return (r['profile'], r['clock']) == (parent['profile'], parent['clock'])

            a, = [r for r in table('anchors') if same(r) and r['axis'] == 'control' and r['subset'] == 'all']
            part = {(r['support'], r['stage']): r for r in rows if same(r)}
            self.assertEqual(len(part), 23)
            totals = [part[s, 'all'] for s in ('complete', 'partial', 'none')]
            self.assertEqual([r['histories'] for r in totals],
                             [parent[x] for x in ('complete', 'incomplete', 'unobserved')])
            self.assertEqual([r['measured'] for r in totals],
                             [parent['complete_warning'], parent['incomplete_warning'], '0'])
            for col in ('usable', 'measured', 'reference', 'flagged'):
                self.assertEqual(sum(int(r['blocks_'+col]) for r in totals),
                                 int(a['concern' if col == 'flagged' else col]))
            for (s, stage), row in part.items():
                for prefix in ('', 'flagged_'):
                    def n(k):
                        return int(row[prefix+k])
                    self.assertEqual(n('measured'), n('both')+n('removed'))
                    self.assertEqual(n('reference'), n('both')+n('introduced'))
                    self.assertEqual(n('measured')+n('introduced')+n('neither'),
                                     0 if s == 'none' else int(row['flagged' if prefix else 'histories']))
                if stage == 'all' and s != 'complete':
                    for col in ('histories', 'measured', 'reference', 'flagged', 'removed', 'introduced'):
                        self.assertEqual(int(row[col]), sum(int(r[col]) for (k, t), r in part.items()
                                                           if k == s and t != 'all'))
