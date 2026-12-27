from pathlib import Path
import tempfile
import unittest

import numpy as np

from . import forward_summary as final
from .test_forward_report import example


def records(n):
    rng = np.random.default_rng(28028)
    for i in range(n):
        a = example(final.study.schedule(i)[1])
        for key in ('active','link','early','consensus'):
            v = a[...,final.original.COLUMNS.index(key)]
            v[:] = rng.random(v.shape)<(.12 if key=='early' else .78)
        for key in ('information','joint','velocity','scatter',*final.study.METHODS):
            v = a[...,final.original.COLUMNS.index(key)]
            v += rng.integers(-9,10,size=v.shape)
        yield i,a


class ForwardSummaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = final.speed_gate.load()

    def test_same_as_reference(self):
        def models(x):
            return {**final.original.estimates(x),**final.speed_gate.estimates(x,self.spec)}
        stop = 90
        data = list(records(stop))
        new = list(final.summarize(iter(data),stop,self.spec,batch_blocks=3,confirm=36))
        key = lambda r:(r['model'],r['case'],r['size'],r['horizon_s'])
        for first in (0,36):
            ref = final.original.summarize(((i-first,v) for i,v in data[first:]),stop-first,models)
            table = {key(r):r for r in new if r['first']==first}
            count = 0
            for v in ref:
                count += 1
                row = table[key(v)]
                for field,value in v.items():
                    if field.startswith('mean_') and value!='':
                        # A different addition order may round a tie in the fourth decimal differently.
                        self.assertAlmostEqual(row[field],value,delta=.00010001)
                    else:
                        self.assertEqual(row[field],value,(field,key(v)))
                if v['model']=='combined':
                    self.assertEqual(row['combined_pp'],0.)
                    self.assertEqual(row['combined_se_pp'],0.)
            self.assertEqual(count,len(table))

    def test_errors_and_pairing(self):
        def fixed():
            for i in range(54):
                a = example(final.study.schedule(i)[1])
                if i<18:
                    a[:,:,2,:,final.original.COLUMNS.index('combined')] += 10.
                yield i,a
        table = list(final.summarize(fixed(),54,self.spec,batch_blocks=2,confirm=18))
        raw = [r for r in table if r['model']=='raw']
        for r in raw:
            expected = 0. if r['first'] else 50./3.
            self.assertAlmostEqual(r['combined_pp'],expected,places=4)
            self.assertAlmostEqual(r['combined_se_pp'],expected,places=4)
            self.assertEqual(r['n'],2*r['controls'])
            self.assertEqual(r['accurate'],r['ahead']+r['behind'])

    def test_no_partial_replication(self):
        table = list(final.summarize(records(54),54,self.spec,confirm=36))
        self.assertTrue(table)
        self.assertTrue(all(r['first']==0 for r in table))
        self.assertEqual(final.CONFIRM,23040)

    def test_bad_groups(self):
        for n,limit,chunk in [(35,36,2),(37,36,2),(36,35,1),(36,36,0),(36,36,33)]:
            with self.assertRaises(ValueError):
                list(final.groups(records(n),limit,chunk))
        for data in ([(1,example(10.))]*36,[(i,np.zeros(3)) for i in range(36)]):
            with self.assertRaises(ValueError):
                list(final.groups(data,36,3))
        with self.assertRaises(ValueError):
            list(final.summarize([],36,self.spec,confirm=1))

    def test_available_batches(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            for i in range(41):
                (path/f'{i:06d}.gz').touch()
            (path/'000041.part').touch()
            self.assertEqual(final.completed(path),(41,36))
            (path/'000042.gz').touch()
            with self.assertRaises(ValueError):
                final.completed(path)
