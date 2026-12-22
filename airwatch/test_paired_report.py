from copy import deepcopy
from unittest import TestCase

from .paired_report import reconcile
from .reserve_audit import compare
from .test_reserve_audit import fixture


class PairedReportTests(TestCase):
    def setUp(self):
        self.data = compare([fixture()])
        self.clips = {'test/clip':'fixture'}

    def test_independent_counts_and_deltas(self):
        results = list(reconcile(self.data,self.clips))
        self.assertEqual([(r['role'],r['gained'],r['lost']) for r in results],
                         [('secondary',1,0),('target',1,0)])

    def test_corrupt_ledger_rejected(self):
        changes = [('group','projected',14),('clip','paired',5),('aircraft','scope','unknown'),
                   ('timing','over_budget',90),('timing','ms95',float('nan')),
                   ('transitions','count',2**20),('confusion','count',80),
                   ('group','found_deg50',181),('errors','reference','DA42')]
        for table,field,value in changes:
            changed = deepcopy(self.data)
            changed[table][0][field] = value
            with self.subTest(table=table,field=field),self.assertRaises(ValueError):
                list(reconcile(changed,self.clips))

    def test_missing_error_or_duplicate_clip(self):
        for table in ('group','clip','timing','confusion','errors','transitions'):
            for change in ('missing','duplicate'):
                changed = deepcopy(self.data)
                if change=='missing':
                    changed[table].pop()
                else:
                    changed[table].append(changed[table][0])
                with self.subTest(table=table,change=change),self.assertRaises(ValueError):
                    list(reconcile(changed,self.clips))

    def test_unmatched_types_have_separate_ledger(self):
        row = dict(clip='test/clip',group='fixture',arm='analyzer',frame=2,track=5,
                   role='unexplained',reference=None,predicted='DA62')
        self.data['errors'].append(row)
        with self.assertRaisesRegex(ValueError,'error ledger'):
            list(reconcile(self.data,self.clips))
        for row in self.data['timing']:
            if row['arm']=='analyzer':
                row['unexplained_calls']+=1
        self.assertEqual(len(list(reconcile(self.data,self.clips))),2)
