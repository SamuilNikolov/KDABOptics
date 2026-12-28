"""Deterministic checks of signed absolute gaps and the synthetic replay."""
import csv
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from .absolute_gap import COLUMNS,estimate,evaluate,main
from .age_provenance import Tags,compare


class AbsoluteTests(unittest.TestCase):
    def setUp(self):
        self.t=np.r_[2.:7.,10.:15.]

    def history(self,delta=-42.,low=.6,high=.6,v=70.,mask=True,pad=0.):
        return estimate(delta,v,self.t,mask,low,high,padding_m=pad)

    def test_stale(self):
        self.assertTrue(self.history().late.classify()['inside'])
        self.assertTrue(self.history(low=0.,high=0.).late.classify()['behind'])
        self.assertTrue(self.history(low=-.55,high=1.35).late.classify()['unresolved'])
        self.assertTrue(self.history(delta=21.,low=-.3,high=-.3).late.classify()['inside'])

    def test_full_pass_vs_step_and_change(self):
        gap=np.array([np.full(10,40.),np.where(self.t>8.,40.,0.),np.full(10,-40.)])
        p=self.history(gap,0.,0.)
        z=np.zeros_like(self.t)
        tags=Tags(z,np.ones(10,int),z,z)
        differential=compare(gap,70.,self.t,True,tags)
        np.testing.assert_allclose(differential.lower,[0.,40.,0.])
        np.testing.assert_array_equal(p.late.classify()['ahead'],[True,True,False])
        np.testing.assert_array_equal(p.sustained().classify()['ahead'],[True,False,False])
        np.testing.assert_array_equal(p.sustained().classify()['behind'],[False,False,True])
        np.testing.assert_array_equal(p.sustained().classify()['unresolved'],[False,True,False])

    def test_minimum_and_threshold(self):
        enough=np.r_[True,False,True,True,False,False,True,True,False,True]
        self.assertTrue(self.history(20.,0.,0.,v=8.,mask=enough).late.classify()['ahead'])
        self.assertTrue(self.history(-20.,0.,0.,mask=enough).late.classify()['behind'])
        self.assertTrue(self.history(20.,0.,0.,pad=.1).late.classify()['unresolved'])
        self.assertTrue(self.history(v=7.99).late.classify()['missing'])
        enough[2]=False
        self.assertTrue(self.history(mask=enough).late.classify()['missing'])

    def test_missing_and_outlier(self):
        d=np.full_like(self.t,-42.)
        d[[0,5]]=np.nan
        d[1]=400.
        p=self.history(d,.5,.7,pad=2.).sustained()
        np.testing.assert_allclose([p.lower,p.upper],[-9.,9.])
        d[6:8]=np.nan
        self.assertTrue(self.history(d).early.classify()['missing'])

    def test_invalid(self):
        for kw in (dict(low=.7),dict(low=np.nan),dict(high=np.inf),dict(pad=-1.),dict(pad=np.nan)):
            with self.assertRaises(ValueError):
                self.history(**kw)
        for t in ([],[0.]*8,self.t[::-1],[np.nan],np.arange(33)):
            with self.assertRaises(ValueError):
                estimate(0.,70.,t,True,0.,0.)

    def rows(self):
        return [dict(zip(COLUMNS,(str(i),t,-42.,70.,.55,.65))) for i,t in enumerate(self.t)]

    def test_csv(self):
        rows=self.rows()
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'record.csv'
            with path.open('w',newline='') as f:
                w=csv.DictWriter(f,COLUMNS)
                w.writeheader()
                w.writerows(rows)
            out=StringIO()
            with patch('sys.argv',['absolute_gap',str(path),'--padding-m','10']),redirect_stdout(out):
                main()
        data=json.loads(out.getvalue())
        self.assertEqual(data['sustained'],dict(decision='inside',lower_m=-13.5,upper_m=13.5))
        self.assertEqual(evaluate(rows[:5])['late'],dict(decision='missing',lower_m=None,upper_m=None))
        for change in (dict(sample=' '),dict(sample='0'),dict(forward_mps='nan'),dict(snapshot_s=2.)):
            with self.assertRaises(ValueError):
                evaluate(rows[:-1]+[dict(rows[-1],**change)])

    def test_public_tables(self):
        from .check_absolute_gap import check
        self.assertEqual(check(),816)


if __name__=='__main__':
    unittest.main()
