import unittest

from .gate_selection import rank


class RankingTests(unittest.TestCase):
    def compare(self,**spec):
        controls,shifts = [],[]
        for m,(starts,active,radial,main,small) in spec.items():
            controls.extend(dict(scope=scope,method=m,packets=36000,paired=35000,
                                 starts=starts if scope=='all' else 20,active=active)
                            for scope in ('all','DA42'))
            shifts.append(dict(method=m,axis='radial',raw=radial,stations=320))
            for axis,size,value in [('vertical',25,main),('sloped',25,3),('east',25,7),
                                    ('lateral',15,small),('lateral',10,2)]:
                shifts.append(dict(method=m,axis=axis,size=size,accurate=value))
        return rank(controls,shifts,spec)

    def test_inclusive_limits_and_failed_ranking(self):
        ranked = self.compare(angle60=(0,0,0,20,20),a=(2,35,16,10,0),b=(1,36,16,11,0),
                              c=(1,35,17,12,0),d=(1,35,16,0,0))
        self.assertEqual([r['method'] for r in ranked],list('dbca'))
        self.assertEqual([r['eligible'] for r in ranked],[True,False,False,False])
        self.assertEqual(ranked[0]['limit_ratio'],1.)

    def test_ranking_uses_only_named_arms_and_breaks_ties(self):
        ranked = self.compare(z=(0,1,0,5,2),d=(0,1,0,5,2),c=(1,1,0,5,2),
                              b=(0,1,0,5,1),a=(1,1,0,6,0))
        self.assertEqual([r['method'] for r in ranked],list('adzcb'))
        self.assertEqual(ranked[0]['target'],9)
        self.assertEqual(ranked[0]['small'],0)
