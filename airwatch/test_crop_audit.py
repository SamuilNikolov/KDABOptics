import unittest

import numpy as np

from .crop_audit import evaluate,labels,probabilities


class ClassifierAuditTests(unittest.TestCase):
    def test_background(self):
        logits = np.zeros((3,15))
        logits[:,0] = 10
        self.assertEqual(labels(probabilities(logits)),dict(top=None,strict=None,consistent=None))
        logits[1,0] = np.nan
        with self.assertRaises(ValueError):
            probabilities(logits)

    def test_scale_disagreement(self):
        logits = np.zeros((3,15))
        logits[:,1] = 1000.
        self.assertEqual(labels(probabilities(logits))['consistent'],'C172P')
        logits[0,0] = 1500.
        result = labels(probabilities(logits))
        self.assertEqual(result['strict'],'C172P')
        self.assertIsNone(result['consistent'])

    def test_unknown_target(self):
        def net(patches):
            self.assertEqual(patches.shape,(3,2,56,96))
            logits = np.zeros((3,15))
            logits[:,1] = 10.
            return logits
        samples = [('taxi','C182',np.zeros((3,2,56,96)))]
        rows = evaluate(samples,dict(fixed=net))
        self.assertEqual(len(rows),3)
        for row in rows:
            self.assertEqual(row['wrong'],1)
            self.assertNotIn('correct',row)
