import unittest

from .check_evidence_pass import METRICS, derive, rows, verify
from .evidence_film import at


class EvidencePassTests(unittest.TestCase):
    def test_no_future_decision(self):
        stamps = [.26, .48, .61]
        self.assertIsNone(at(stamps,.25))
        self.assertEqual(at(stamps,.26),0)
        self.assertEqual(at(stamps,.60999),1)
        self.assertEqual(at(stamps,.8),2)

    def test_one_replayed_episode(self):
        result = verify()
        self.assertAlmostEqual(result['alert_s'],5.26)
        self.assertAlmostEqual(result['cleared_s'],13.26)
        self.assertEqual(result['history_only'],10)
        self.assertEqual(result['positive_50'],10)
        self.assertEqual(result['positive_500'],0)

    def test_invalid_alignment_and_support_are_rejected(self):
        folder = METRICS/'evidence_865'
        p,h = rows(folder/'position.csv'),rows(folder/'height.csv')
        with self.assertRaises(ValueError):
            derive([dict(p[0],when='0.14'),*p[1:]],h)
        with self.assertRaises(ValueError):
            derive(p,[dict(h[0],history='0'),*h[1:]])
