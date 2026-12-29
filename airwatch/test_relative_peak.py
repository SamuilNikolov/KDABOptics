import unittest

from .relative_peak import history,screen


class RelativePeakTests(unittest.TestCase):
    def test_previous_only(self):
        x=[(j,j*.1,.4) for j in range(5)]+[(5,.5,.9),(6,.6,None),(7,2.,.8)]
        y=list(history(x,1.))
        self.assertEqual(y[5],(5,5,.4))
        self.assertAlmostEqual(y[6][2],(2.+.9)/6.)
        self.assertEqual(y[7],(7,0,None))
        self.assertIsNone(y[4][-1])
        with self.assertRaises(ValueError):
            list(history(x+x,1.))

    def test_screen(self):
        self.assertEqual(screen(.7,.6,'recent',.1),'precision')
        self.assertEqual(screen(.7,.6,'recent',.09),'accepted')
        self.assertEqual(screen(.7,.6,'recent',.11),'screened')
        self.assertEqual(screen(.7,None,'recent',.11),'warmup')
        self.assertEqual(screen(.7,None,'absolute',.61),'accepted')
        self.assertEqual(screen(None,None,'recent',0.),'unconfirmed')


if __name__=='__main__':
    unittest.main()
