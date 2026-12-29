import unittest

import numpy as np

from .second_lock import Proposal,consider,continuity,follow


class Reacquisition(unittest.TestCase):
    def setUp(self):
        self.fit=(150,np.array([[1.,2.,3.],[55.,0.,1.]]))
        self.candidate=Proposal(210,(14,9),[],np.array([[111.,2.,5.],[55.,0.,1.]]))

    def test_gap_guard(self):
        p=self.candidate
        self.assertEqual(consider('replace',p,(14,10),195,self.fit),'active')
        self.assertEqual(consider('replace',p,(14,10),194,self.fit),'replace')
        self.assertEqual(consider('guard',p,(14,10),150,self.fit),'replace')
        self.assertEqual(consider('guard',p,p.key,150,self.fit),'unchanged')
        self.assertEqual(consider('guard',p,(14,10),150,None),'motion')
        with self.assertRaises(ValueError):
            consider('guard',p,(15,1),150,self.fit)

    def test_implausible_jump_time_and_drift(self):
        for i,j,v in ((0,0,40.),(0,2,10.),(1,1,15.)):
            p=Proposal(210,(14,9),[],self.candidate.prediction.copy())
            p.prediction[i,j]+=v
            self.assertFalse(continuity(self.fit,p))
            self.assertEqual(consider('replace',p,(14,10),150,self.fit),'replace')
        for s in (210,211,-99):
            self.assertFalse(continuity((s,self.fit[1]),self.candidate))

    def test_never_assign_without_a_designation(self):
        self.assertEqual(follow(None,{},[],{210:self.candidate},'guard'),([],{},[]))
