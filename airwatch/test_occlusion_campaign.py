from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from . import occlusion_batch as batch,occlusion_controls,occlusion_recorded,weather_campaign
from .occluded_change import POLICIES


class CampaignTests(unittest.TestCase):
    def test_worker_ignores_incomplete_receipts(self):
        with TemporaryDirectory() as temp,patch.object(batch,'ready',return_value=True), \
             patch.object(batch,'sequential') as run,patch.object(weather_campaign,'LOGS',Path(temp)/'locks'):
            root = Path(temp)
            with self.assertRaises(ValueError):
                batch.batch(root,batch.now()+timedelta(minutes=1))
            run.assert_not_called()
            (root/'Occlusion885').mkdir()
            with self.assertRaises(FileExistsError):
                batch.batch(root,batch.now()+timedelta(minutes=1))

    def test_controls_are_nested(self):
        spec = dict(actor='C172P',profile='matched')
        def row(n,k):
            return dict(scheduled=n,measured=n,anchors=n,**dict.fromkeys(POLICIES,0),lost=k)
        obj = dict(seconds=600,groups=[row(59,1),row(60,2)])
        occlusion_controls.validate(spec,obj)
        obj['groups'][0]['strict'] = 1
        with self.assertRaises(ValueError):
            occlusion_controls.validate(spec,obj)

    def test_abstentions_and_bad_support(self):
        data = {case:dict(eligible=0,verified=0,policies={
            m:dict(early=False,first=None) for m in POLICIES}) for case in occlusion_recorded.CASES}
        occlusion_recorded.validate(None,data)
        data['side25']['policies']['timed']['early'] = True
        with self.assertRaises(ValueError):
            occlusion_recorded.validate(None,data)
