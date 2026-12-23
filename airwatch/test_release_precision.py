import math
import unittest
from itertools import product

from .release_precision import interval,paired,contrasts,PRIMARY,TAIL


class PairedBoundTests(unittest.TestCase):
    def test_extremes_and_endpoints(self):
        for n in (1,100,1600):
            self.assertEqual(interval(0,n)[0],0)
            self.assertAlmostEqual(interval(0,n)[1],1.-TAIL**(1/n))
            self.assertAlmostEqual(interval(n,n)[0],TAIL**(1/n))
            self.assertEqual(interval(n,n)[1],1)
        for p in interval(37,100):
            self.assertAlmostEqual(37*math.log(.37/p)+63*math.log(.63/(1-p)),-math.log(TAIL))
        for x in ((0,0),(2,1),(-1,2),(1.1,2),(0,4,.8)):
            with self.assertRaises(ValueError):
                interval(*x)

    def test_exhaust_small_pairs(self):
        for a,b,c,d in product(range(4),repeat=4):
            if a+b+c+d:
                row = paired(a+b+c+d,a+b,a+c,b,c)
                self.assertLessEqual(row['low'],row['delta'])
                self.assertGreaterEqual(row['high'],row['delta'])
        for x in ((10,5,5,6,6),(10,6,6,5,5),(10,6,6,3,4)):
            with self.assertRaises(ValueError):
                paired(*x)

    def test_paired_evidence_and_inventory(self):
        data = []
        for f,m in product(('circuit','maneuver'),('m','angle60')):
            for p,h,axis,size,k in PRIMARY:
                data.append(dict(family=f,method=m,profile=p,delay_ms=h,axis=axis,size=size,
                                 stations=1600,**{k:900 if m=='m' else 800,
                                 k+'_base_gained':105,k+'_base_lost':5}))
        r = list(contrasts(data,'m'))
        self.assertEqual(len(r),12)
        self.assertGreater(r[0]['low'],0.)
        self.assertAlmostEqual(r[0]['delta'],.0625)
        with self.assertRaises(ValueError):
            list(contrasts(data+data,'m'))
