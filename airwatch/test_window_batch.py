from contextlib import nullcontext,redirect_stdout
from datetime import timedelta
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import window_batch as worker


class BatchTests(unittest.TestCase):
    def test_require_finished_dependencies(self):
        with TemporaryDirectory() as tmp,patch.object(worker,'lock',return_value=nullcontext()), \
             patch.object(worker,'sequential') as run,redirect_stdout(io.StringIO()):
            root = Path(tmp)
            until = worker.now()+timedelta(minutes=2)
            with self.assertRaises(ValueError):
                worker.batch(root,worker.now())
            for name in ('batch905','sight906','camera905'):
                (root/(name+'.err')).touch()
                (root/(name+'.out')).write_text('Complete test\n')
            with self.assertRaises(ValueError):
                worker.batch(root,until)
            run.assert_not_called()
            with patch.object(Path,'glob',return_value=range(1728)):
                worker.batch(root,until)
            run.assert_called_once_with(root,until,[('Window908',1728,worker.window_camera.run,(root/'Cadence836',))])
            (root/'window908.err').touch()
            with self.assertRaises(FileExistsError):
                worker.batch(root,until)
