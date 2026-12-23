import unittest
import numpy as np

from .conditional_allowance import parameters,radius,summarize


class AllowanceTests(unittest.TestCase):
    def test_rare_group_not_drowned_by_large_group(self):
        rng = np.random.default_rng(97)
        profiles = [(rng.uniform(0,5,1000),np.full(1000,2.)),(rng.uniform(8,12,25),np.ones(25))]
        choices = parameters(profiles)
        self.assertLess(choices['pooled']['k'],3.)
        for shape,r in choices.items():
            for q,s in profiles:
                cover = np.mean(q<=radius(s,shape,r['b'],r['k']))
                if shape!='pooled':
                    self.assertGreaterEqual(cover,.95)
        for k in ('floor','quadrature'):
            self.assertLessEqual(choices[k]['mean_radius'],choices['worst']['mean_radius'])
        with self.assertRaises(ValueError):
            parameters([([0.],[0.])])

    def test_empty_and_ungrounded_bounds(self):
        params = dict(b=3.,k=1.)
        data = np.array([[3.,4.],[1.,2.],[4.,1.],[3.,0.]])
        r = summarize(data,'enu','floor',params)
        self.assertEqual((r['covered'],r['positive'],r['positive_covered'],r['vertical_exclusion']),(1,1,1,0))
        with self.assertRaises(ValueError):
            summarize(data,'enu','invalid',params)
        with self.assertRaises(ValueError):
            parameters([])
