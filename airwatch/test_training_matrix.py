from itertools import product
from unittest import TestCase

from . import training_matrix as tm


def data():
    seeds = (811,819)
    main,other = [],[]
    for family,seed,(actor,phase),source in product(tm.ALL,seeds,tm.SUBSETS,tm.SOURCES):
        row = dict(family=family,seed=seed,actor=actor,phase=phase,source=source,
                   n=100,correct=70,wrong=4,missed=10,withheld=16)
        if source!='rain':
            row.update(paired=68,switches=1,gained=6,lost=3,changed=10)
        if family in tm.FAMILIES:
            main.append(dict(row))
        if family in (*tm.broad_audit.CONTROLS,'Broad'):
            row['area'] = row.pop('source')
            row['abstained'] = row.pop('withheld')
            if source!='rain':
                for key in ('gained','lost'):
                    row[key+'_calls'] = row.pop(key)
            other.append(row)
    return main,other,seeds


class TrainingMatrixTests(TestCase):
    def test_crosscheck_catches_disagreement_and_duplicate_keys(self):
        left,right,seeds = data()
        tm.matrix(left,right,seeds)
        with self.assertRaisesRegex(ValueError,'unexpected'):
            tm.matrix(left[:-1],right,seeds)
        with self.assertRaisesRegex(ValueError,'duplicate'):
            tm.matrix(left+[left[0]],right,seeds)
        right[0].update(missed=11,abstained=15)
        with self.assertRaisesRegex(ValueError,'conflicting'):
            tm.matrix(left,right,seeds)

    def test_equal_opportunities_and_partial_order(self):
        left,right,seeds = data()
        index = tm.matrix(left,right,seeds)
        scope = ('all','all','rain')
        index['Broad',811,*scope].update(correct=80,withheld=6)
        index['Broad',819,*scope].update(correct=80,wrong=5,withheld=5)
        rows,pairs = tm.comparison(index,seeds,*scope)
        self.assertEqual(len(rows),7)
        self.assertEqual(len(pairs),21)
        totals = {r['family']:r for r in rows}
        self.assertEqual(totals['Broad']['undominated_seeds'],2)
        self.assertEqual(totals['Balanced']['undominated_seeds'],1)
        self.assertEqual(totals['Broad']['correct_pct'],80.)
        pair, = [r for r in pairs if r['a']=='Balanced' and r['b']=='Broad']
        self.assertEqual((pair['a_better'],pair['b_better'],pair['tradeoff'],pair['tie']),(0,1,1,0))
        index['Broad',819,*scope]['n'] += 1
        with self.assertRaisesRegex(ValueError,'unequal'):
            tm.comparison(index,seeds,*scope)

    def test_repaint_accounting(self):
        left,right,seeds = data()
        row = next(r for r in left if r['source']=='body')
        for change in [dict(changed=3),dict(paired=60),dict(switches=70),dict(n=0),dict(missed=-1)]:
            with self.assertRaises(ValueError):
                tm.canonical(dict(row,**change))
        with self.assertRaises(ValueError):
            tm.matrix(left,right,[811,811])
