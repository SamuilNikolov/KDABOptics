import unittest

from .paced_stereo import run_stream,order
from .paced_stereo_audit import clock
from .paced_stereo_report import exposure


class Group:
    def __init__(self):
        self.slots=[]

    def step(self,s,left,right):
        if (s,s)!=(left[0],right[0]):
            raise AssertionError('different slots')
        self.slots.append(s)
        return []


def see(s,x):
    return [s],True,0.


class PacedStereoTests(unittest.TestCase):
    def test_real_clocks_match_slots(self):
        for capacity in (1,2):
            tracker=Group()
            frames=[(s,None,None) for s in (0,1,3)]
            rows=run_stream(frames,(see,see),tracker,capacity,lambda:None)
            self.assertEqual(tracker.slots,[0,1,3])
            timing=list(clock(rows,capacity))
            self.assertGreaterEqual(timing[-1][0][-1],.1)
            self.assertEqual([r[0][0] for r in timing],[0,1,3])

    def test_slots_and_opening_frame(self):
        for frames in [[],[(1,None,None)],[(0,0,0),(0,1,1)]]:
            with self.assertRaises(ValueError):
                run_stream(frames,(see,see),Group(),2,lambda:None)
        self.assertEqual(list(order(['A','B'])),[('A',1),('A',2),('B',2),('B',1)])

    def test_invalid_clock_rejected(self):
        x=dict(slot=0,clock=[0.,0.,.001,.002,.001,.04,.045,.048],fit_s=.008,available=True)
        y=dict(slot=1,clock=[.01,.034,.035,.038,.041,.052,.056,.058],fit_s=.008,available=True)
        self.assertEqual(len(list(clock([x,y],2))),2)
        with self.assertRaises(ValueError):
            list(clock([x,y],1))
        with self.assertRaises(ValueError):
            list(clock([dict(x,fit_s=.040)],1))
        with self.assertRaises(ValueError):
            list(clock([dict(x,clock=[.001,0.,.001,.002,.001,.04,.045,.048])],1))

    def test_joint_deadlines(self):
        def rows(values):
            return {i:dict(finish_s=i/30.+v,slot=i,registered=1,changed_a=0,changed_b=0,
                           admit_s=i/30.,service_s=v,fit_s=.004,ready_s=i/30.)
                    for i,v in enumerate(values)}
        obs=rows([.047,.005,.120])
        base=rows([.008,.04,.12])
        sim=rows([.007,.008,.040])
        report=exposure(obs,base,sim,1)
        self.assertEqual(report['late33'],2)
        self.assertEqual(report['new_late33'],1)
        self.assertEqual(report['saved33'],1)
        self.assertEqual(report['missed_by_model100'],1)
        with self.assertRaises(ValueError):
            exposure(obs,base,{},1)
