import unittest

from .parallax_report import Group


def result(low,high,sign,link='verified'):
    return dict(link=link,status='bounded',control=[[-10.,10.]]*3+[[low,high]],truth=[25.],signs=[sign])


class ParallaxReportTests(unittest.TestCase):
    def test_exclusion_and_support(self):
        g = Group()
        for r in (dict(status='ambiguous'),result(-20.,10.,1),result(-100.,20.,0),
                  result(-10.,10.,1,'wrong'),result(2.,30.,1),result(-100.,-30.,-1)):
            g.add(r,0)
        x = g.output()
        self.assertEqual((x['raw'],x['wrong_raw'],x['signed'],x['reverse']),(4,1,1,1))
        self.assertEqual((x['matched'],x['false_any'],x['false_component']),(2,2,2))
        self.assertEqual((x['narrow'],x['within5'],x['mid_error_n']),(1,1,4))

    def test_open_interval_and_unrelated_axis(self):
        g = Group()
        g.add(result(-10.,None,1),0)
        r = result(-10.,10.,1)
        r['control'][1] = [-24.,-2.]
        g.add(r,0)
        x = g.output()
        self.assertEqual((x['raw'],x['matched'],x['signed'],x['within25']),(2,1,1,0))
        self.assertEqual((x['false_any'],x['false_component'],x['open']),(1,0,1))
