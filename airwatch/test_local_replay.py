from contextlib import redirect_stdout
from datetime import datetime,timedelta,timezone
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from .local_replay import collect,run,task_keys


class ReplayRunnerTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = datetime.now(timezone.utc)
        self.until = self.now+timedelta(minutes=1)
        self.specs = [{'seed':i} for i in range(3)]
        self.plan = {'seeds':(0,1,2)}
        self.called = []

    def evaluate(self,k):
        self.called.append(k['seed'])
        return [k['seed']**2]

    def validate(self,k,rows):
        if rows!=[k['seed']**2]:
            raise ValueError('incorrect value')

    def execute(self):
        with patch('airwatch.local_replay.lock'),redirect_stdout(StringIO()):
            return run(self.root,self.until,self.plan,self.specs,self.evaluate,self.validate)

    def test_checkpoint_and_resume(self):
        with patch('airwatch.local_replay.utc',side_effect=[self.now]*3+[self.until]):
            self.assertFalse(self.execute())
        self.assertEqual(self.called,[0])
        self.assertEqual(list(collect(self.root,self.specs,self.validate,True)),[(self.specs[0],[0])])
        with self.assertRaisesRegex(ValueError,'inventory'):
            list(collect(self.root,self.specs,self.validate))
        self.assertTrue(self.execute())
        self.assertTrue(self.execute())
        self.assertEqual(self.called,[0,1,2])
        self.assertEqual([v for k,v in collect(self.root,self.specs,self.validate)],[[0],[1],[4]])
        self.plan['version'] = 2
        with self.assertRaisesRegex(ValueError,'plan changed'):
            self.execute()

    def test_changed_task_duplicate_or_expired(self):
        self.assertTrue(self.execute())
        self.specs.reverse()
        with self.assertRaisesRegex(ValueError,'changed task'):
            self.execute()
        with self.assertRaisesRegex(ValueError,'duplicate'):
            list(task_keys(self.plan,[{},{}]))
        self.until = self.now-timedelta(seconds=5)
        with self.assertRaisesRegex(ValueError,'deadline'):
            self.execute()

    def test_invalid_result_never_published(self):
        self.evaluate = lambda k:[-1]
        with self.assertRaisesRegex(ValueError,'incorrect value'):
            self.execute()
        self.assertEqual(list((self.root/'jobs').iterdir()),[])
