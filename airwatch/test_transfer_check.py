import unittest
import numpy as np

from .transfer_check import count,evaluate_crop,status


BOX = [0,0,20,10]


class TransferTest(unittest.TestCase):
    def test_distinguish_missing_pair_and_abstention(self):
        result = dict(box=BOX,prediction=None)
        self.assertEqual(status(result,[],BOX),'no_pair')
        self.assertEqual(status(result,[dict(box=BOX)],BOX),'abstain')
        self.assertEqual(status(result,[dict(box=BOX)],[90,90,120,130]),'miss')
        self.assertEqual(status(dict(result,prediction='C172P'),[dict(box=BOX)],BOX),'typed')

    def test_preserve_denominators(self):
        rows = [dict(outcome='miss',direct=None,manual='DA42',width=25),
                dict(outcome='abstain',direct=None,manual='DA42',width=59),
                dict(outcome='no_pair',direct='DA42',manual=None,width=325),
                dict(outcome='typed',direct='B739',manual=None,width=324)]
        counts = count('trial',rows)
        self.assertEqual(counts['targets'],4)
        self.assertEqual(counts['located'],3)
        self.assertEqual(counts['direct_empty'],1)
        self.assertEqual(counts['manual_empty'],2)
        self.assertEqual(counts['below60'],1)
        self.assertEqual(counts['above324'],1)

    def test_no_mask_and_one_valid(self):
        class Head:
            def __init__(self,pred):
                self.pred = pred
            def predict(self,g,d):
                return None,self.pred
        empty = Head(None)
        valid = Head(np.array([.5,.2,.2,.05,.05]))
        planes = [np.zeros((100,100),'u1')]*2
        self.assertIsNone(evaluate_crop([empty,empty],planes,BOX))
        self.assertEqual(evaluate_crop([empty,valid],planes,BOX),'C172P')
