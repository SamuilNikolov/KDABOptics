import unittest

import numpy as np

from .screen_report import counts
from .screen_vote import STATUS, SHIFTS, actions, project, screen
from .fit_consistency import RULES


class ScreenVoteTests(unittest.TestCase):
    def test_rejection_never_rewinds(self):
        n=6
        v=np.full(n,20.)
        v[1]=7.
        x=np.arange(n,dtype=float)
        x[4]=v[4]=np.nan
        bit=1<<RULES.index(('scatter',10.))
        masks=np.array([1+bit,1,1,1,0,1])
        short=np.array([0,0,bit,0,0,0])
        idx=np.array([[0,1,2,3,4,5,-1]])
        kept=idx!=5
        status,p,_=screen(x,v,idx,kept,masks,short,'scatter10')
        self.assertEqual([STATUS[j] for j in status[0]],
                         ['used','slow','short','inconsistent','no_fit','lost','no_recent_frame'])
        self.assertTrue(np.isnan(p[0,1:]).all())
        with self.assertRaises(ValueError):
            screen(x,v,idx+1,kept,masks,short,'original')

    def test_projection_and_confirmation(self):
        z=np.zeros((1,13))
        v=z+40.
        band=project(z,z,v,z,z,z)
        np.testing.assert_allclose(band[0,0],[-2.8,2.8])
        labels=actions(band)[SHIFTS.index(25),1,0]
        self.assertEqual(labels.tolist(),[2,0,2,1,1,1,1,1,1])
        band[:,6:]=np.nan
        later=actions(band)[SHIFTS.index(25),1,0]
        self.assertEqual(later.tolist(),[2,0]+[3]*7)

    def test_wrong_replaced_by_silence(self):
        a=np.full((3,7),3)
        b=a.copy()
        a[1,0]=0
        b[:,0]=-1
        a[2,0:2]=[-1,0]
        result=counts(a,b,0)
        self.assertEqual(result['avoided_wrong'],2)
        self.assertEqual(result['avoided_by_silence'],1)
        self.assertEqual(result['both'],1)
        self.assertEqual(result['lost_support'],1)
        self.assertEqual(counts(b,b,-15)['wrong'],3)


if __name__=='__main__':
    unittest.main()
