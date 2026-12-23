from contextlib import redirect_stdout
from datetime import timedelta
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .elevation_batch import now, ready, sequential


class BatchTests(unittest.TestCase):
    def test_control_receipts(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            out, err = root/'startup853.out', root/'startup853.err'
            err.touch()
            out.write_text('running\n')
            self.assertFalse(ready(root))
            out.write_text('x'*700+'\nComplete today\n')
            self.assertTrue(ready(root))
            err.write_text('error')
            with self.assertRaises(RuntimeError):
                ready(root)

    def test_stops_after_checkpoint_and_never_replaces(self):
        called = []
        def run(ok, folder, until):
            called.append(folder.name)
            print(folder.name)
            (folder/'jobs').mkdir(parents=True)
            (folder/'jobs'/'one.json').touch()
            return ok
        tasks = [(name,1,run,(name!='B',)) for name in 'ABC']
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
            root = Path(tmp)
            self.assertFalse(sequential(root,now()-timedelta(seconds=1),tasks))
            self.assertFalse(called)
            until = now()+timedelta(minutes=1)
            self.assertFalse(sequential(root,until,tasks))
            self.assertEqual(called,['A','B'])
            self.assertEqual((root/'a.out').read_text(),'A\n')
            with self.assertRaises(FileExistsError):
                sequential(root,until,tasks)
            self.assertEqual(called,['A','B'])
