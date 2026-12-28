import random
import unittest

from .elapsed_transfer import Reading,transfer,vote
from .irregular_clocks import evaluate,instrument,observation


class ElapsedTests(unittest.TestCase):
    def test_release(self):
        from .check_irregular import check
        self.assertEqual(check(),144)

    def test_no_double_count_of_first_reference(self):
        a=Reading(5.5,30,57.,5.)
        b=Reading(6.,55,58.,None)
        first,second=transfer([a,b])
        self.assertIsNone(first['vote'])
        self.assertEqual(first,list(transfer([a]))[0])
        self.assertAlmostEqual(sum(second['vote'])/2.,6.)
        self.assertLess(second['ordinal'][1],6.)
        self.assertIsNone(second['pulse'])

    def test_intersection_and_hull(self):
        self.assertEqual(vote([(2.,3.),(1.,5.),(4.,6.)]),(2.,5.))
        self.assertIsNone(vote([(1.,3.),None,(4.,5.)]))
        self.assertEqual(vote([(1.,3.),(3.,3.),(5.,7.)]),(3.,3.))

    def test_backward_timer_and_stale_reference(self):
        first=Reading(1.,30,10.,1.)
        for dt in (-.1,16.):
            x=list(transfer([first,Reading(2.,60,10.+dt,None)]))[1]
            self.assertIsNone(x['elapsed'])
            self.assertIsNone(x['anchor'])
            self.assertIsNone(x['vote'])
        x=list(transfer([first,Reading(8.,240,17.,None)]))[1]
        self.assertIsNone(x['elapsed'])
        self.assertIsNotNone(x['vote'])
        with self.assertRaises(ValueError):
            list(transfer([first,first]))

    def test_dual_failure_and_rejection(self):
        a=Reading(10.,300,30.,10.)
        sample=(1,0,8,12.,360,350,32.,12.,12.,1,0.,'usable')
        for scene in ('wall_reset','timer_reset'):
            b=observation(sample,scene)
            self.assertIsNone(list(transfer([a,b]))[1]['vote'])
        b=observation(sample,'dual_reset')
        self.assertLess(list(transfer([a,b]))[1]['vote'][1],12.)
        c=observation(sample,'pulse_drift')
        self.assertGreater(c.pulse,12.)
        self.assertAlmostEqual(sum(list(transfer([a,c]))[1]['vote'])/2.,12.)

    def test_missing_links_and_support_are_recorded(self):
        times=[2.,3.,4.,5.,6.,10.,11.,12.,13.,14.]
        rows=[dict(packet=i,completion_s=t+.2 if i!=0 else None,exposure_s=t,run=2,draw=5,
                   status='no_fix' if i==0 else 'dropped' if 5<=i<8 else 'usable',
                   snapshot_s=t,forward_mps=60.,along_residual_m=-12.) for i,t in enumerate(times)]
        marks=[dict(slot=int(t*30),packet=i,draw=5,run=2,exposure_s=t,
                    reading_s=t,age_reading_s=.2) for i,t in enumerate(times)]
        inputs=list(instrument(rows,marks,random.Random(63)))
        self.assertEqual(inputs,list(instrument(rows,marks,random.Random(63))))
        self.assertTrue(all(x[5]<=x[4] for x in inputs))
        cases=list(evaluate(rows,inputs,'regular'))
        self.assertTrue(all(r[8]=='missing' for r in cases))
        self.assertEqual(cases[0][2:4],(4,2))
        rows[7]['status']='usable'
        fixed=list(evaluate(rows,inputs,'regular'))[0]
        self.assertEqual(fixed[8:11],('inside','behind','ahead'))
        marks[2]['slot']+=1
        with self.assertRaises(ValueError):
            list(instrument(rows,marks,random.Random(63)))
