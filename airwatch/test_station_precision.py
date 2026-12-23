import math
import unittest

from .station_precision import binary


class PrecisionTests(unittest.TestCase):
    def test_stratified_variance_and_pairing(self):
        data = [('a',1,True,False),('a',2,False,True),('b',3,True,False),
                ('b',4,True,False),('b',5,True,False)]
        r = binary(data)
        self.assertEqual((r['stations'],r['strata'],r['gained'],r['lost']),(5,2,4,1))
        self.assertAlmostEqual(r['candidate']['estimate'],.8)
        self.assertAlmostEqual(r['difference']['estimate'],.6)
        self.assertAlmostEqual(r['difference']['se'],.4)
        self.assertAlmostEqual(r['reference']['se'],.2)
        self.assertIsNone(r['candidate']['unseen_upper'])
        paired = binary([(s,i,a,a) for s,i,a,b in data])
        self.assertEqual(paired['difference']['se'],0.)
        self.assertGreater(paired['difference']['high'],0.)

    def test_no_false_certainty_at_endpoint(self):
        a = binary([(i%4,i,False,True) for i in range(320)])
        for k in ('candidate','reference'):
            x = a[k]['unseen_upper']
            self.assertGreater(x,0.)
            self.assertAlmostEqual((1.-x)**320,.05)
        self.assertAlmostEqual(a['candidate']['high'],math.sqrt(math.log(40.)/640.))
        self.assertEqual(a['difference']['low'],-1.)
        self.assertIsNone(binary([('s',1,False,False)])['difference']['se'])

    def test_no_implicit_exclusions_or_repeated_stations(self):
        row = ('A',1,True,False)
        for bad in ([],[row,row],[row,('B',1,True,True)],[('A',1,True,None)]):
            with self.assertRaises(ValueError):
                binary(bad)
        with self.assertRaises(ValueError):
            binary([row],0.)
