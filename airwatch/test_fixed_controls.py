from copy import deepcopy
import unittest
from unittest.mock import patch

from .fixed_controls import jobs,verify,wait_for_memory


class ControlChecks(unittest.TestCase):
    def test_pilot_and_counterbalancing(self):
        inputs=[('trainer','sunset'),('twin62','backlight'),('twin42','backlight'),('climb','cold-front')]
        plan=list(jobs(inputs))
        self.assertEqual(plan,list(jobs(reversed(inputs))))
        self.assertEqual({shot for shot,sky,mode in plan[:4]},{'twin42','twin62'})
        self.assertEqual([m for s,w,m in plan],['fixed','trim','trim','fixed']*2)

    def test_control_coverage_and_drift(self):
        a=dict(summary=dict(shot='x',sky='y',profile='Guarded 811',edge=1280,mode='registered'),
               cameras=[1,2],samples=[dict(slot=0,views=[[],[]],available=True)])
        b=deepcopy(a)
        b['summary']['mode']='fixed'
        b['samples'][0]['views'][1]=[{'a':2}]
        self.assertEqual(verify(a,b,'fixed'),0)
        b['samples'][0]['views'][0]=[{'a':2}]
        self.assertEqual(verify(a,b,'fixed'),1)
        b['samples'][0]['slot']=1
        with self.assertRaises(ValueError):
            verify(a,b,'fixed')

    def test_stop_during_low_memory(self):
        with patch('airwatch.fixed_controls.sufficient',return_value=False):
            with self.assertRaises(InterruptedError):
                wait_for_memory(1024,lambda:True)
