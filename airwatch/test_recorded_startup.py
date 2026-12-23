from copy import deepcopy
import unittest
from unittest.mock import patch

from .check_recorded_startup import compare
from .recorded_region_report import pair,summarize
from .recorded_startup_campaign import block,validate
from .recorded_startup_report import changes
from .test_recorded_region import CASES,METHODS,fixture,replay


class RecordedStartupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        clip,state = fixture()
        cls.spec = dict(clip='WX_Heavy_departure_DA42',seed=0)
        cls.original = [replay(clip,state,c,m) for c in CASES for m in METHODS]
        with patch('airwatch.recorded_startup_campaign.signals',return_value=state):
            cls.results = list(block(None,clip,cls.spec['clip'],0))

    def test_verified_baseline(self):
        validate(self.spec,self.results,self.original)
        changed = deepcopy(self.results)
        changed[0]['counts']['verified'] -= 1
        with self.assertRaises(ValueError):
            validate(self.spec,changed,self.original)
        changed = deepcopy(self.results)
        changed[-1]['counts']['calibrating'] = 1
        with self.assertRaises(ValueError):
            validate(self.spec,changed,self.original)

    def test_change_panels(self):
        data = list(pair(self.spec,self.results))
        summary = list(summarize(data))
        ctrl = list(summarize(pair(self.spec,self.original)))
        deltas = list(changes(data))
        self.assertEqual(compare(summary,deltas,ctrl,[self.spec['clip']],1),70)
        deltas[0]['gained'] += 1
        with self.assertRaises(ValueError):
            compare(summary,deltas,ctrl,[self.spec['clip']],1)
