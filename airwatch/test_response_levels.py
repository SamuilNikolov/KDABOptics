from itertools import product
import unittest

from . import response_levels as grid


class ResponseLevelTests(unittest.TestCase):
    def test_non_monotonicity(self):
        self.assertEqual(grid.minimum([.85,.9,.95,.89,.9]),100)
        self.assertEqual(grid.minimum([.85,.9,.95,.91,.99]),15)
        self.assertIsNone(grid.minimum([.91,.94,.95,.92,.89]))
        with self.assertRaises(ValueError):
            grid.minimum([.9,.95])

    def test_losses(self):
        x = grid.partition(dict(stations=100,raw=91,signed=85,prompt=65,accurate=51))
        self.assertEqual(list(x.values()),[9,6,20,14,51])
        with self.assertRaises(ValueError):
            grid.partition(dict(stations=100,raw=91,signed=85,prompt=65,accurate=68))

    def test_grid_and_multiplicity(self):
        methods = ('a','b')
        rows = [dict(family=f,profile=p,delay_ms=h,axis=a,method=m,size=s,stations=1600,raw=1600,
                     signed=1600,prompt=1440,accurate=1200) for f,p,h,a,m,s in product(
                         grid.confirm.N,grid.check_gate.SETTINGS,(0,200),grid.AXES,methods,grid.SIZES)]
        result = list(grid.summary(rows,methods))
        self.assertEqual(len(result),144)
        self.assertEqual(grid.COMPARISONS,2160)
        self.assertTrue(all(x['signed_supported_m']==10 and x['prompt_observed_m']==10
                            and x['prompt_supported_m'] is None for x in result))
        for changed in (rows[:-1],rows+[rows[-1]]):
            with self.assertRaises(ValueError):
                list(grid.summary(changed,methods))
