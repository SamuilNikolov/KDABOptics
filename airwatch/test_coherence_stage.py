import time
from pathlib import Path
import unittest

from . import coherence_stage as stage


class StageTests(unittest.TestCase):
    def test_reject_blind_and_partial(self):
        for end in (180,181,1098):
            with self.assertRaises(ValueError):
                next(stage.study(Path('.'),None,end,time.time()+10))

    def test_gates(self):
        row = dict(path_checks={},candidates={},change=None,path=None)
        self.assertEqual(stage.reached(row),1)
        row['change'] = dict(estimate_m=30.,z=2.,scatter=1.,boundary_m=21.,after=4,ramp_z=2.)
        self.assertEqual(stage.reached(row),2)
        row['change']['z'] = 4.
        self.assertEqual(stage.reached(row),3)
        row['candidates']['2.8'] = {}
        self.assertEqual(stage.reached(row),4)
        row['candidates']['4.4'] = {}
        self.assertEqual(stage.reached(row),5)
        row['path'] = dict(level=0.)
        self.assertEqual(stage.reached(row),6)
        row['path_checks']['path'] = 30.
        self.assertEqual(stage.reached(row),7)
        row['path_checks']['path_level'] = 30.
        self.assertEqual(stage.reached(row),8)
