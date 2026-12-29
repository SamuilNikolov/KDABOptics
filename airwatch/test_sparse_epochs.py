import csv
from pathlib import Path
import unittest

import numpy as np

from .sparse_epochs import estimate,readings,RULES


class SparseTimingTests(unittest.TestCase):
    def test_two_tags_disagree(self):
        ok=np.ones((1,5),bool)
        v=np.full((1,5),50.)
        z=np.zeros_like(v)
        tag=np.array([[0.,1.,np.nan,np.nan,np.nan]])
        n,result=estimate(z,v,ok,z,z,tag)
        self.assertEqual(n[0],2)
        np.testing.assert_allclose(result['agree2'],[[-3.5,53.5]])
        np.testing.assert_allclose(result['mean2'],[[21.5,28.5]])
        np.testing.assert_array_equal(result['prefer3'],result['reserve'])

    def test_omission_and_shift_equivariance(self):
        rng=np.random.default_rng(453)
        v=rng.uniform(10,80,(18,5))
        d=rng.normal(0,5,v.shape)
        p=rng.random(v.shape)
        frame=rng.uniform(-.2,0,v.shape)
        ok=v>0.
        w=np.where(rng.random(v.shape)<.5,p+1.,np.nan)
        n,a=estimate(d,v,ok,frame,p,w)
        _,b=estimate(d+25,v,ok,frame,p,w)
        for key in RULES:
            np.testing.assert_allclose(a[key]+25,b[key],rtol=0,atol=1.e-9)
        self.assertTrue((a['omit_one'][:,0]<=a['prefer3'][:,0]).all())
        self.assertTrue((a['omit_one'][:,1]>=a['prefer3'][:,1]).all())
        np.testing.assert_array_equal(a['agree2'][n!=2],a['prefer3'][n!=2])

    def test_distinct_failure_models(self):
        p=np.zeros((1,5))
        keep=np.array([[False,True,True,True,True]])
        def fixture(name):
            return readings(p,np.full(5,.5),p,p+1,keep,name)[0]
        np.testing.assert_array_equal(fixture('outage'),[np.nan,.5,np.nan,np.nan,np.nan])
        np.testing.assert_array_equal(fixture('one_early'),[np.nan,1.,.5,.5,.5])
        np.testing.assert_array_equal(fixture('shared'),[np.nan,0.,0.,0.,0.])

    def test_paired_aggregates(self):
        root=Path(__file__).resolve().parents[1]/'docs/metrics'
        with (root/'sparse_epochs.csv').open() as f:
            rows={(r['pattern'],r['fault'],r['tag_count'],r['method']):r for r in csv.DictReader(f)}
        self.assertEqual(len(rows),720)
        for (p,f,g,m),r in rows.items():
            ref=rows[p,f,g,'prefer3']
            def value(row,k):
                return int(row[k]) if k!='false' else int(row['behind'])+int(row['ahead'])
            for k in ('false','new_minus25','new_plus25'):
                self.assertEqual(value(r,k),value(ref,k)+int(r['added_'+k])-int(r['lost_'+k]))
            if g=='all':
                self.assertEqual(int(r['eligible']),2832)
                for k in ('eligible','ahead','behind','inside','unresolved','new_minus25','new_plus25'):
                    self.assertEqual(int(r[k]),sum(int(rows[p,f,part,m][k]) for part in
                                     ('none','one','two','three_plus') if (p,f,part,m) in rows))
