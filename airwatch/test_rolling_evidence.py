import unittest

import numpy as np

from .rolling_evidence import (CHANGE,HORIZON,N,RULES,decode,encode,marks,rolling,score)
from .rolling_report import results
from .rolling_study import randomize


class RollingEvidenceTests(unittest.TestCase):
    def test_change_is_causal(self):
        d=np.zeros((3,N))
        d[0,CHANGE:]=40
        d[1,CHANGE:]=-40
        z=np.zeros_like(d)
        output=rolling(d,z+30,z==0,z,z,z)
        self.assertTrue((output[:,:2,:]==0).all())
        for k in ('recent','either','adjacent'):
            a=output[:,:,RULES.index(k)]
            np.testing.assert_array_equal(a[:,2],[2,2,0])
            np.testing.assert_array_equal(a[:,3],[1,-1,0])
        report=score(output[:1,:,RULES.index('either')],'onset',40)
        self.assertEqual(report.first[0],1)
        self.assertEqual(report.sustained[0],2)
        self.assertTrue(report.pre_ok[0])

    def test_no_backdating_and_no_fill(self):
        a=decode([b'IIAMAAUMI',b'AAMMIMIMA',b'UUMMMMMMM'])
        result=score(a,'onset',25)
        np.testing.assert_array_equal(result.first,[0,6,-1])
        np.testing.assert_array_equal(result.sustained,[3,-1,-1])
        np.testing.assert_array_equal(result.pre_ok,[True,False,False])
        np.testing.assert_array_equal(result.pre_wrong,[False,True,False])
        np.testing.assert_array_equal(result.reverted,[True,False,False])
        np.testing.assert_array_equal(encode(a),[b'IIAMAAUMI',b'AAMMIMIMA',b'UUMMMMMMM'])
        info=results(a,a,np.tile(np.arange(HORIZON)+.05,(3,1)),'onset',25,result)
        self.assertEqual(info['sustained_median_s'],3.05)
        self.assertEqual(info['censored'],2)
        self.assertEqual(info['no_decision'],1)
        self.assertEqual(info['wrong_first'],0)
        self.assertEqual(info['sustained_without_control_call'],0)

    def test_disagreement_and_missingness(self):
        v=np.full((3,N),30.)
        d=np.zeros_like(v)
        ok=np.ones_like(v,dtype=bool)
        ok[0,-1]=False
        ok[1,-2]=False
        ok[2,-4:]=False
        z=np.zeros_like(d)
        y=rolling(d,v,ok,z,z,z)
        np.testing.assert_array_equal(y[:,-1,RULES.index('recent')],[3,0,3])
        np.testing.assert_array_equal(y[:,-1,RULES.index('agree2')],[0,0,3])
        np.testing.assert_array_equal(y[:,-1,RULES.index('adjacent')],[3,3,3])
        d[1,-2]=40.
        y=rolling(d,v,v>0,z,z,z)
        self.assertEqual(y[1,-1,RULES.index('recent')],2)

    def test_clock_and_draw_pairing(self):
        draw=randomize()
        for x,y in zip(draw,randomize(),strict=True):
            np.testing.assert_array_equal(x,y)
        t,age,primary,aux,missing,keep,offset,noise=draw
        self.assertTrue((np.diff(t,axis=1)>.98).all())
        extra=.5*(np.arange(N)>=CHANGE)
        def run(k):
            return marks(age,extra,aux,missing,primary,k)
        np.testing.assert_array_equal(run('primary'),primary)
        np.testing.assert_allclose(run('verified'),age+extra+aux)
        self.assertTrue(np.isnan(run('gap')[:,CHANGE:CHANGE+3]).all())
        np.testing.assert_allclose(run('sparse')-run('shared'),
                                   np.where(missing<.4,np.nan,extra),equal_nan=True,atol=1.e-9)
        self.assertFalse(np.isnan(age).any())

    def test_reject_malformed(self):
        for s in (b'UUMM',b'AIMUBZUIA'):
            with self.assertRaises(ValueError):
                decode([s])
        with self.assertRaises(ValueError):
            score(np.zeros((2,9)),'onset',0)
