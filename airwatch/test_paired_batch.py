import unittest
from contextlib import nullcontext
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from . import paired_batch as batch


class QueueTests(unittest.TestCase):
    def test_wait_and_protect(self):
        until = batch.now()+timedelta(minutes=1)
        with TemporaryDirectory() as tmp,patch.object(batch,'lock',return_value=nullcontext()), \
             patch.object(batch.window_batch,'batch') as first,patch.object(batch,'sequential') as seq:
            root = Path(tmp)
            first.return_value = False
            self.assertFalse(batch.batch(root,until))
            seq.assert_not_called()
            first.return_value = True
            batch.batch(root,until)
            args = root/'Cadence836',
            seq.assert_called_once_with(root,until,[('Runway911',1728,batch.runway_camera.run,args),
                                                   ('Closure909',288,batch.closure_campaign.run,args)])
            (root/'closure909.err').touch()
            with self.assertRaises(FileExistsError):
                batch.batch(root,until)
            self.assertEqual(first.call_count,2)
