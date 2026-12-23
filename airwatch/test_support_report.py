from copy import deepcopy
import unittest

from flight import Fleet
from .check_support import reconcile
from .phase_campaign import measure
from .phase_inputs import scenario
from .phase_report import summarize as phase_summary
from .support_report import disposition,summarize


class SupportReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        f = Fleet()
        original,derived = [],[]
        for noise in ('matched','rough_bearing','short_memory'):
            spec = dict(actor='DA42',phase='base',seed=0,hz=5,condition=noise)
            obj = measure(f,spec)
            original.extend(dict(spec,**r,**obj['reference'],control=obj['rows'][0]) for r in obj['rows'])
            derived.extend(disposition(scenario(f,**spec),spec,obj))
        cls.refs = [r for r in phase_summary(original) if r['scope']=='all']
        cls.data = list(summarize(derived))

    def test_original_counts(self):
        self.assertEqual(reconcile(self.refs,self.data),24)
        row, = [r for r in self.data if r['condition']=='rough_bearing' and r['case']=='radial150']
        self.assertEqual(row['original'],1)
        self.assertEqual(row['supported'],0)

    def test_invalid_pairs(self):
        for records in (self.data[1:],self.data+[self.data[1]]):
            with self.assertRaises(ValueError):
                reconcile(self.refs,records)
        for field in ('aligned','original','weak_optical_step','supported','supported_5m'):
            bad = deepcopy(self.data)
            bad[0][field] += 1
            with self.subTest(field=field),self.assertRaises(ValueError):
                reconcile(self.refs,bad)
