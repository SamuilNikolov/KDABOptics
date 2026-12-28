from pathlib import Path
import unittest

from .intake_timeout import check,screen


class ReleaseTests(unittest.TestCase):
    def test_release(self):
        path=Path(__file__).resolve().parents[1]/'docs'/'metrics'/'intake_check.csv'
        self.assertEqual(check(path),12)

    def test_timeout_cannot_reacquire_without_a_reset(self):
        history=[(1,.1,10.,'observed'),(3,.8,None,'weak'),(4,1.1,11.,'observed'),
                 (9,2.11,14.,'observed'),(10,2.2,14.,'observed')]
        out=list(screen(history))
        self.assertEqual([x[2] for x in out],['accepted','weak','accepted','lost_lock','lost_lock'])
        self.assertIsNone(out[-1][1])
        self.assertEqual(out[:3],list(screen(history[:3])))

    def test_invalid_features(self):
        with self.assertRaises(ValueError):
            list(screen([(1,.1,20.,'ambiguous')]))
        with self.assertRaises(ValueError):
            list(screen([(1,.1,None,'weak'),(2,.1,None,'weak')]))

    def test_intake_pair_geometry(self):
        from .intake_spacing import candidates
        left=[(.92,50,40)]
        right=[(.87,106,40),(.89,120,74),(.95,40,41),(.93,61,44)]
        choices=list(candidates(left,right,16))
        self.assertEqual(len(choices),1)
        self.assertEqual(choices[0][1:5],(50,40,106,40))
