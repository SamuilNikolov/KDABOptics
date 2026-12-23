from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import refit_batch as batch,weather_campaign
from .gap_evidence import Packet
from .refit_camera import chronological,validate,POLICY,CASES


class CameraRefits(unittest.TestCase):
    def test_incomplete_first_alert_is_final(self):
        def packets():
            yield Packet(.2,.2,None),{},dict(methods={})
            yield Packet(.4,.4,None),{},dict(methods={POLICY:{}})
            raise AssertionError('future data requested')
        i,fit = chronological(packets())
        self.assertEqual((i,fit['status']),(1,'insufficient_history'))
        with self.assertRaises(ValueError):
            chronological([])

    def test_no_refit_for_unchecked_or_silent(self):
        rows = {k:dict(state='unchecked') for k in CASES}
        validate(None,rows)
        rows['side25']['fit'] = {}
        with self.assertRaises(ValueError):
            validate(None,rows)

    def test_refuse_partial_or_existing_batch(self):
        with TemporaryDirectory() as temp,patch.object(weather_campaign,'LOGS',Path(temp)/'locks'), \
                patch.object(batch,'ready',return_value=True),patch.object(batch,'sequential') as launch:
            root = Path(temp)
            until = batch.now()+timedelta(minutes=2)
            with self.assertRaises(ValueError):
                batch.batch(root,until)
            (root/'Refit896.err').touch()
            with self.assertRaises(FileExistsError):
                batch.batch(root,until)
            launch.assert_not_called()
