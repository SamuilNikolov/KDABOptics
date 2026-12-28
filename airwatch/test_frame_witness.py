import unittest

from .frame_witness import change,classify,score,witness
from .check_frame_witness import check


class OpticalMarkTests(unittest.TestCase):
    def test_released(self):
        self.assertEqual(check(),105)

    def test_no_future_pulse_or_zero_fill(self):
        updates=list(witness([(0.,0.,None),(1.,1.6,1.),(2.,2.6,None),(5.,5.6,None)]))
        self.assertIsNone(updates[0][0]['index'])
        self.assertIsNone(updates[2][0]['direct'])
        for rule in ('index','hold','agree'):
            self.assertAlmostEqual(sum(updates[2][0][rule])/2.,2.)
            self.assertIsNone(updates[3][0][rule])

    def test_step_revealed_only_by_separate_sequence(self):
        samples=[(1.,1.,1.),(2.,2.6,None)]
        current,conflict=list(witness(samples))[-1]
        self.assertTrue(conflict)
        self.assertIsNone(current['agree'])
        self.assertAlmostEqual(sum(current['index'])/2.,2.)
        self.assertAlmostEqual(sum(current['hold'])/2.,2.6)

    def test_fault_can_be_shared(self):
        current,conflict=list(witness([(1.,1.,1.),(2.6,2.6,None)]))[-1]
        self.assertFalse(conflict)
        self.assertGreater(current['agree'][0],2.)
        mark=(1,2,3,360,12.,12.,.2,12.005,1)
        self.assertEqual(change(mark,12.8,'joint_dropout'),(12.6,12.6,None))
        self.assertAlmostEqual(change(mark,12.8,'shared600')[2],12.605)

    def test_order_and_direction_boundary(self):
        with self.assertRaises(ValueError):
            list(witness([(2.,1.,2.),(2.,1.,None)]))
        self.assertEqual(classify(20.,20.,0),'ahead')
        self.assertEqual(classify(-20.,-20.,0),'behind')
        self.assertEqual(classify(-20.,10.,0),'unresolved')

    def test_pulses_do_not_restore_missing_radio(self):
        times=[2.,3.,4.,5.,6.,10.,11.,12.,13.,14.]
        rows=[dict(completion_s=t+.7,packet=i,status='usable' if i<7 else 'dropped',
                   forward_mps=60.,along_residual_m=-12.,snapshot_s=t) for i,t in enumerate(times)]
        marks=[(0,0,i,int(t*30),t,t,.2,t,1) for i,t in enumerate(times)]
        self.assertTrue(all(row[9]=='missing' for row in score(rows,marks,'completion')))
        rows[7]['status']='usable'
        labels={r[1]:r[9] for r in score(rows,marks,'completion')}
        self.assertEqual(labels['tag'],'ahead')
        self.assertEqual(labels['direct'],'inside')
