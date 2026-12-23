from fractions import Fraction as Q
from itertools import combinations
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from . import align_exposures as ac
from .run import exposure_times

EXAMPLES = Path(__file__).resolve().parents[1]/'docs/examples'
TIMES = EXAMPLES/'synthetic_exposures.csv'
MARKS = EXAMPLES/'synthetic_marks.csv'


class AlignmentTests(unittest.TestCase):
    def test_round_trip(self):
        with TemporaryDirectory() as folder:
            dest = Path(folder)/'aligned'
            info = ac.process(TIMES,MARKS,'1.5',25,dest)
            self.assertTrue(info['within_budget'])
            self.assertAlmostEqual(info['rate_ppm'],35.)
            self.assertAlmostEqual(info['absolute_bound_ms'],6.5)
            self.assertAlmostEqual(info['change_bound_ms'],5.02)
            times = exposure_times(dest/'exposures.csv')
            self.assertEqual(len(times),6)
            self.assertAlmostEqual(times[4]-times[3],.068*1.000035)
            self.assertTrue((dest/'timing.json').is_file())
            with self.assertRaises(FileExistsError):
                ac.process(TIMES,MARKS,'1.5',25,dest)

    def test_budget_and_independent_failure(self):
        with TemporaryDirectory() as folder:
            dest = Path(folder)/'aligned'
            self.assertFalse(ac.process(TIMES,MARKS,1,4,dest)['within_budget'])
            self.assertFalse(dest.exists())
            f = Path(folder)/'wrong.csv'
            f.write_text(MARKS.read_text().replace('1000.045,1000.055','1000.08,1000.09'))
            info = ac.process(TIMES,f,1,25,dest)
            self.assertFalse(info['within_budget'])
            self.assertFalse(dest.exists())
            self.assertAlmostEqual(info['checks'][0]['outside_ms'],29.99825)
            self.assertAlmostEqual(info['rate_ppm'],35.)

    def test_epoch_and_full_duration(self):
        times = [Q(0),Q(600),Q(1200)]
        def mark(t):
            y = 1800000000 + Q(t)*Q('1.000035')
            return Q(t), y-Q('.005'), y+Q('.005')
        fit = [mark(t) for t in times]
        out,result = ac.align(times,fit,[mark(4),mark(1199)],Q('1.5'),Q(10))
        self.assertFalse(result['within_budget'])
        self.assertLess(result['absolute_bound_ms'],6.501)
        self.assertAlmostEqual(result['change_bound_ms'],13.,places=3)
        self.assertEqual(out[-1],1800001200.042)

    def test_feasible_vertices(self):
        # Compare with all pairs of active strip boundaries, including exact marks.
        rng = Random(77)
        for _ in range(25):
            marks = [(Q(i),Q(i)-Q(rng.randrange(0,40),100),
                      Q(i)+Q(rng.randrange(0,40),100)) for i in range(6)]
            k,b,v = ac.bounds(marks)
            self.assertTrue(all(a<=k*x+b<=c for x,a,c in marks))
            vertices = set()
            for (x,a,c),(y,d,e) in combinations(marks,2):
                for u in (a,c):
                    for w in (d,e):
                        m = (w-u)/(y-x)
                        intercept = u-m*x
                        if all(lo<=m*t+intercept<=hi for t,lo,hi in marks):
                            vertices.add((m,intercept))
            self.assertTrue(vertices)
            for t in (0,Q('2.3'),5):
                for f in (min,max):
                    self.assertEqual(f(m*t+h for m,h in vertices), f(m*t+h for m,h in v))

    def test_scouting_budget(self):
        times = [Q(i,30) for i in range(36001)]
        def pulse(t,half,extra=0):
            y = 1800000000 + Q(t)*Q('1.000035') + Q(extra,1000)
            return Q(t), y-Q(half,1000), y+Q(half,1000)
        for width in (1,5,10,17):
            fit = [pulse(i,width) for i in (0,600,1200)]
            check = [pulse(i,width) for i in (300,900)]
            out,result = ac.align(times,fit,check,Q('1.5'),Q(25))
            self.assertEqual(result['within_budget'],width<17)
            self.assertAlmostEqual(result['absolute_bound_ms'],width+1.5,places=3)
            self.assertAlmostEqual(result['change_bound_ms'],2*width+3,places=3)
            self.assertAlmostEqual(result['rate_ppm'],35.)
            self.assertEqual(len(out),36001)
        fit = [pulse(i,5) for i in (0,600,1200)]
        check = [pulse(300,5,30),pulse(900,5,-30)]
        _,result = ac.align(times[::60],fit,check,Q('1.5'),Q(25))
        self.assertFalse(result['within_budget'])
        self.assertEqual([x['outside_ms'] for x in result['checks']],[25.,25.])

    def test_bad_order_and_gaps(self):
        with TemporaryDirectory() as d:
            path = Path(d)/'bad.csv'
            for data in ('0,0\n2,0.2','0,0.1\n1,0.1','0,NaN\n1,0.2'):
                path.write_text('frame,exposure_s\n'+data)
                with self.assertRaises(ValueError):
                    ac.local_times(path)
            for raw in ('check,0.4,1,1','check,0,1,1\ncheck,0.4,1,1','check,0.1,2,1\ncheck,0.4,1,1'):
                path.write_text(','.join(ac.COLUMNS)+'\nfit,0,1,1\nfit,1,2,2\n'+raw)
                with self.assertRaises(ValueError):
                    ac.read_marks(path)

    def test_inconsistent_or_extrapolated(self):
        with self.assertRaises(ValueError):
            ac.bounds([(Q(t),Q(x),Q(x)) for t,x in [(0,0),(1,1),(2,3)]])
        fit,check = ac.read_marks(MARKS)
        for a,b,jitter,budget in [(-1,1,0,25),(0,2,0,25),(0,.1,0,25),(0,1,-1,25),(0,1,0,0)]:
            with self.assertRaises(ValueError):
                ac.align([Q(a),Q(b)],fit,check,jitter,budget)
