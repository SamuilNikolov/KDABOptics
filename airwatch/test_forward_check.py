import csv
from pathlib import Path
import tempfile
import unittest

import numpy as np

from . import forward_check as check
from . import forward_summary as summary
from .test_forward_summary import records


class PublicCheckTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = summary.speed_gate.load()
        cls.rows = list(summary.summarize(records(36),36,cls.spec))

    def test_constants(self):
        self.assertEqual(check.CONFIRM,summary.CONFIRM)
        self.assertEqual(check.BLOCK,summary.study.BLOCK)
        self.assertEqual(check.VIEWS,summary.V)
        self.assertEqual(set(check.CASES),set(summary.study.CASES))
        self.assertEqual(check.SIZES,tuple(map(str,summary.study.SIZES)))
        self.assertEqual(set(check.METHODS),set(summary.study.METHODS+('blend',)+summary.speed_gate.POLICIES))

    def test_read(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'report.csv'
            summary.save(path,self.rows)
            data = check.read(path)
            self.assertEqual(len(data),2184)
            self.assertIn('large_bias','\n'.join(check.describe(data)))
            with path.open('w',newline='') as f:
                csv.writer(f).writerow([*check.FIELDS,'case'])
            with self.assertRaises(ValueError):
                check.read(path)

    def test_two_ranges(self):
        rows = list(summary.summarize(records(72),72,self.spec,confirm=36))
        self.assertEqual(len(check.verify(rows,confirm=36)),4368)
        with self.assertRaises(ValueError):
            check.verify([r for r in rows if r['first']==0],confirm=36)

    def test_figure_requires_confirmation(self):
        try:
            from . import forward_figure
        except ModuleNotFoundError as exc:
            if exc.name!='PIL':
                raise
            self.skipTest('Pillow is only needed to render charts')
        with self.assertRaises(ValueError):
            forward_figure.figure(check.verify(self.rows))

    def test_empty_errors(self):
        v = np.zeros(summary.study.SHAPE)
        rows = list(summary.summarize(((i,v) for i in range(36)),36,self.spec))
        check.verify(rows)
        with self.assertRaises(ValueError):
            check.verify([dict(rows[0],mean_error_m=0.),*rows[1:]])

    def test_corruption(self):
        for change in (dict(n=1),dict(pp=1.),dict(se_pp=-1.),dict(false=1000),
                       dict(ahead=-1),dict(combined_pp='nan'),dict(eligible=1000),
                       dict(mean_error_m=4000.),dict(behind=999),dict(case='other')):
            with self.subTest(change=change),self.assertRaises(ValueError):
                check.verify([dict(self.rows[0],**change),*self.rows[1:]])
        for table in ([],self.rows[:-1],self.rows+self.rows[:1]):
            with self.assertRaises(ValueError):
                check.verify(table)
