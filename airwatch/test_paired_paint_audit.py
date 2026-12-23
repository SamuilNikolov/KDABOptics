import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from .paired_paint_audit import check_table,step_count,evaluate,stability,VARIANTS,decide,pool,ACTORS


def pair(a,b):
    return dict(**decide(a,b),stock=b)


class PairedAuditTests(unittest.TestCase):
    def test_sampled_clock(self):
        self.assertEqual(step_count([1,1,1,2,3,4,3,4,3],2),2*len(VARIANTS))
        with self.assertRaises(ValueError):
            step_count([1,float('nan')],1)

    def test_reordering_preserves_rows_but_duplicates_fail(self):
        with TemporaryDirectory() as work:
            path = Path(work)/'test.csv'
            path.write_text('actor,n\nDA42,2\nDA62,2\n',encoding='utf8')
            rows = [dict(actor=a,n=2) for a in ('DA62','DA42')]
            check_table(path,rows)
            with self.assertRaises(ValueError):
                check_table(path,[rows[0],rows[0]])

    def test_label_loss_differs_from_switch(self):
        a = pair('DA42','DA42')
        b = pair('DA62',None)
        data = {v:[a,a,a,None] for v in VARIANTS}
        data['red'] = [a,b,None,None]
        results = stability('DA42',data)
        base,agree = results['base'],results['agree']
        self.assertEqual([base[k] for k in ('n','stock_finish_correct','all_correct','any_wrong',
                          'no_type','two_types','some_missing_type','changed','detection_changed')],
                         [4,3,1,1,1,1,1,2,1])
        self.assertEqual([agree[k] for k in ('any_wrong','two_types','changed','some_missing_type')],
                         [0,0,2,2])

    def test_invalid_policy_or_missing_exposure(self):
        data = {v:[pair('DA42',None)] for v in VARIANTS}
        data['blue'][0]['agree'] = 'DA42'
        with self.assertRaisesRegex(ValueError,'inconsistent'):
            stability('DA62',data)
        data['blue'] = []
        with self.assertRaises(ValueError):
            stability('DA62',data)

    def test_pool_reconciles_n(self):
        samples = {}
        stable = []
        for actor in ACTORS:
            data = {v:[pair(actor,None)] for v in VARIANTS}
            samples[actor,'departure'] = dict(data=data)
            stable.extend(dict(seed=811,actor=actor,phase='departure',policy=k,**c)
                          for k,c in stability(actor,data).items())
        rows = evaluate(samples,{})
        total,probes = pool(rows,stable)
        self.assertEqual(total[0]['n'],2)
        self.assertEqual(next(r for r in probes if r['area']=='tail')['n'],6)
        stable[0]['n'] += 1
        with self.assertRaisesRegex(ValueError,'denominators'):
            pool(rows,stable)
