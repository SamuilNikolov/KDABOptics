import unittest
import numpy as np
from .pixel_clock import GRID
from .optical_cutoff import match


class CutoffTests(unittest.TestCase):
    def setUp(self):
        self.x=np.zeros((131,6))
        self.x[:,0]=40.*GRID
        self.x[:,3]=40.
        self.finish=GRID+.03
        self.age=np.full((1,12),.45)
        self.k=np.ones_like(self.age,bool)

    def run_policy(self,name):
        return match(self.x,self.finish,self.age,self.k,50,name)

    def test_no_future(self):
        a=self.run_policy('instant')
        b=self.run_policy('wait100')
        c=self.run_policy('project')
        self.assertTrue((a.code==5).all())
        self.assertTrue(np.isnan(a.value).all())
        self.assertTrue((b.code==0).all())
        self.assertTrue((c.code==6).all())
        np.testing.assert_allclose(b.value,c.value)
        self.assertEqual(c.slot[0,0],10)
        self.x[11,0]+=999.
        np.testing.assert_array_equal(self.run_policy('project').value,c.value)

    def test_never_skip_failed_latest(self):
        self.x[10]=np.nan
        self.assertEqual(self.run_policy('project').code[0,0],4)
        self.x[11]=np.nan
        self.finish[11]=np.nan
        self.assertEqual(self.run_policy('instant').code[0,0],5)
        self.assertEqual(self.run_policy('wait100').code[0,0],4)
        self.x[10]=[100,0,0,40,0,0]
        self.assertEqual(self.run_policy('project').code[0,0],6)
        self.k[0,0]=False
        self.assertEqual(self.run_policy('project').code[0,0],1)

    def test_phase_adjusts_release_and_query(self):
        self.age[:]=.5
        a=match(self.x,self.finish,self.age,self.k,50,'instant',phase_ms=10)
        b=match(self.x,self.finish,self.age,self.k,50,'instant',phase_ms=90)
        self.assertTrue((a.code==5).all())
        self.assertTrue((b.code==0).all())
        self.assertAlmostEqual(b.value[0,0,0],40.*2.59)
        c=match(self.x,self.finish,self.age,self.k,50,'project',phase_ms=10)
        self.assertEqual(c.code[0,0],6)
        self.assertAlmostEqual(c.value[0,0,0],40.*2.51)
        for phase in (-1,100,np.nan):
            with self.assertRaises(ValueError):
                match(self.x,self.finish,self.age,self.k,50,'instant',phase_ms=phase)

    def test_limits(self):
        self.age[0,0]=.1
        self.age[0,1]=np.nan
        self.age[0,2]=.5
        c=self.run_policy('project')
        self.assertEqual(list(c.code[0,:3]),[7,2,0])
        self.finish[10]=GRID[10]+.5
        with self.assertRaises(ValueError):
            self.run_policy('instant')


if __name__=='__main__':
    unittest.main()
