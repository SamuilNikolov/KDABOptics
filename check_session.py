from session_guard import claim,one_session,TrialCompletion
import unittest,tempfile
from pathlib import Path
from unittest.mock import patch

class TestSession(unittest.TestCase):
    def setUp(self):
        # Exercise a real process lock, isolated from the running lab.
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        source=patch('session_guard.__file__',str(Path(tmp.name)/'session_guard.py'))
        source.start()
        self.addCleanup(source.stop)
    def test_signal(self):
        a,b=TrialCompletion(),TrialCompletion()
        self.assertNotEqual(a.option,b.option)
        self.assertRegex(a.option,r'^-OpticsTrialKey=[0-9a-f]{32}$')
        self.assertFalse(a.marker.exists())
        with patch('subprocess.Popen') as job:
            job.poll.side_effect=[None,0]
            def wait(timeout):
                self.assertEqual(timeout,20)
                self.assertTrue(a.marker.exists())
                self.assertFalse(b.marker.exists())
            job.wait.side_effect=wait
            a.finish(job,20)
        self.assertFalse(a.marker.exists())
    def test_reentry_and_release(self):
        with patch('session_guard.socket.socket') as endpoint:
            with claim():
                with self.assertRaisesRegex(RuntimeError,'already starting'):
                    with claim():self.fail()
            with claim():pass
            self.assertEqual(endpoint.call_count,2)
    def test_port_in_use(self):
        with patch('session_guard.socket.socket') as endpoint:
            endpoint.return_value.__enter__.return_value.bind.side_effect=OSError()
            with self.assertRaisesRegex(RuntimeError,'input port'):
                with claim():self.fail()
    def test_after_failure(self):
        @one_session
        def work(arg):
            if arg:raise ValueError()
            return 42
        with patch('session_guard.socket.socket'):
            with self.assertRaises(ValueError):work(True)
            self.assertEqual(work(False),42)
if __name__=='__main__':unittest.main()
