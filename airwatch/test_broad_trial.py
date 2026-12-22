import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from . import broad_trial as trial
from .weather_follow import tasks


class BroadTests(TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial,'print',create=True))

    def test_same_replay_options(self):
        jobs = trial.plan(812)
        self.assertEqual(jobs['Broad812'],['weather_head','Broad812','Edge812','--seed','812',
                                          '--twin-weight','1.0','--consistency','1.5','--width','2'])
        controls = dict(tasks({'Robust812_detector','Edge812_segment','Balanced812_outline'}))
        for prefix in ('LiveRate','PaintCheck'):
            cmd = jobs[prefix+'Broad812'].copy()
            for flag in ('--name','--outline'):
                i = cmd.index(flag)+1
                cmd[i] = cmd[i].replace('Broad812','Balanced812')
            self.assertEqual(cmd,controls[prefix+'Balanced812'])
        with self.assertRaises(ValueError):
            trial.plan(0)

    def test_reject_unfinished_or_unexpected_head(self):
        with TemporaryDirectory() as temp,patch.object(trial,'ROOT',Path(temp)),\
                patch.object(trial,'inputs',return_value=({'width':2},{})),\
                patch.object(trial.subprocess,'run') as launch:
            folder = Path(temp)/'Broad811'
            folder.mkdir()
            trial.run(811)
            with self.assertRaisesRegex(ValueError,'unfinished'):
                trial.run(811,True)
            (folder/'head.json').write_text('{"width":1}')
            (folder/'broad.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'parameters'):
                trial.run(811,True,True)
            launch.assert_not_called()

    def test_recheck_all_outputs_and_resume(self):
        with TemporaryDirectory() as temp,patch.object(trial,'ROOT',Path(temp)),\
                patch.object(trial,'inputs',return_value=({'width':2},{'cache':'digest'})),\
                patch.object(trial,'metrics',return_value={'count':42}),\
                patch.object(trial.subprocess,'run') as launch:
            jobs = list(trial.plan(811))
            def finish(*args,**kwargs):
                folder = Path(temp)/jobs.pop(0)
                folder.mkdir()
                for filename in ('head.json','outline.onnx','frames.csv','summary.csv','full_paint.csv'):
                    (folder/filename).write_text(json.dumps({'width':2}))
            launch.side_effect = finish
            trial.run(811,True)
            trial.run(811,True)
            self.assertEqual(launch.call_count,3)
            folder = Path(temp)/'LiveRateBroad811'
            marker = json.loads((folder/'broad.json').read_text())
            self.assertIn('Broad811/outline.onnx',marker['inputs'])
            (folder/'frames.csv').write_text('altered')
            with self.assertRaisesRegex(ValueError,'stale'):
                trial.run(811,True,True)
            (folder/'frames.csv').unlink()
            with self.assertRaises(FileNotFoundError):
                trial.run(811,True,True)
            self.assertEqual(launch.call_count,3)
