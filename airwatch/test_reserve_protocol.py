"""Protocol checks using only temporary synthetic records, never the actual test footage."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch,Mock

import numpy as np

from . import reserve_protocol as rp
from .reserve_run import infer,sequence,verified,commit


class ReserveTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.store = self.root/'fixtures'
        self.dest = self.root/'result'
        self.plan = dict(candidate='rank',source='known',analyzer=rp.options('rank'))

    def fixture(self):
        for group in rp.TEST:
            for phase in rp.MODES:
                tag = group+'_'+phase
                parent = self.store/tag
                parent.mkdir(parents=True)
                args = rp.arguments(group.removeprefix('WX_'),phase,tag)
                rp.write_once(parent/'request.json',dict(offline=True,arguments=args))
                rp.write_once(parent/'state.json',dict(stage='complete'))
                for actor in rp.MODELS:
                    folder = parent/actor
                    folder.mkdir()
                    rp.write_once(folder/'trial.json',dict(actor=actor))
                    rp.write_once(folder/'film.json',dict(camera_indices=[0],output_fps=30,
                                                       frames=2,serials=[1,2],size=[1280,754]))
                    (folder/'Live.mp4').write_bytes(b'fixture only')
                    (folder/'timestamps.csv').write_text('fixture only')

    def test_freeze_precedes_inventory(self):
        with patch.object(rp,'protocol',return_value=self.plan),patch.object(rp,'inventory') as inputs:
            token = rp.freeze('rank',self.dest)
            inputs.assert_not_called()
            with self.assertRaises(FileExistsError):
                rp.freeze('guarded',self.dest)
            with self.assertRaises(ValueError):
                rp.bind('incorrect',self.dest,self.store)
            self.plan['source'] = 'changed'
            with self.assertRaises(ValueError):
                rp.bind(token,self.dest,self.store)
            inputs.assert_not_called()

    def test_changed_input_fails_closed(self):
        self.fixture()
        with patch.object(rp,'protocol',return_value=self.plan):
            token = rp.freeze('rank',self.dest)
            plan,data = rp.bind(token,self.dest,self.store)
            self.assertEqual(len(data['clips']),20)
            self.assertEqual(plan,self.plan)
            self.assertEqual(rp.bind(token,self.dest,self.store)[1],data)
            next(self.store.glob('*/*/Live.mp4')).write_bytes(b'different')
            with self.assertRaisesRegex(ValueError,'recordings changed'):
                rp.bind(token,self.dest,self.store)

    def test_camera_design_and_candidates(self):
        self.assertTrue(rp.options('guarded')['guard_demand'])
        self.assertFalse(rp.options('rank')['demand_fallback'])
        with self.assertRaises(ValueError):
            rp.options('unlisted')
        self.fixture()
        next(self.store.glob('*/*/film.json')).write_text('{"camera_indices":[1]}')
        with self.assertRaises(ValueError):
            rp.inventory(self.store)

    def test_recognition_sees_only_sensor_and_time(self):
        array = np.zeros((5,6,3),'u1')
        rec = SimpleNamespace(scene=[.1,.1,.2],frames=lambda **kw:enumerate([array]*3),
                              crop=lambda frame:frame[:3])
        engine = Mock()
        engine.step.return_value = []
        records = infer(rec,engine)
        self.assertEqual([r['frame'] for r in records],[0,2])
        self.assertEqual(engine.step.call_count,2)
        for call,t in zip(engine.step.call_args_list,(.1,.2)):
            images,stamp = call.args
            self.assertEqual(stamp,t)
            self.assertEqual(set(images),{0})
            self.assertEqual(images[0].shape,(3,6,3))
            self.assertFalse(call.kwargs)

    def test_resume_only_complete_clips_and_reject_overwrite(self):
        token = rp.identifier(self.plan)
        data = dict(protocol=token,clips={'a':{},'b':{}})
        events = [dict(frame=0,t=.1,observations=[],compute_ms=1.)]
        publish = Mock(side_effect=[events,RuntimeError('interrupted')])
        self.dest.mkdir()
        with redirect_stdout(StringIO()):
            with self.assertRaises(RuntimeError):
                sequence(self.plan,data,publish,self.dest)
            resume = Mock(return_value=events)
            receipt = sequence(self.plan,data,resume,self.dest)
            self.assertEqual([c.args for c in resume.call_args_list],
                             [('a','analyzer'),('b','analyzer'),('b','baseline')])
            self.assertEqual(set(receipt['records']),{'a','b'})
            file = self.dest/'observations'/'00.json'
            with self.assertRaises(FileExistsError):
                commit(file,{})
            with self.assertRaises(ValueError):
                verified(file,dict(index=rp.identifier(data),clip='b',arm='baseline'))
            commit(self.dest/'complete.json',receipt)
            with self.assertRaises(ValueError):
                sequence(self.plan,data,resume,self.dest)
            record = rp.read(file)
            record['data']['frames'][0]['compute_ms'] = 99.
            file.write_bytes(rp.canonical(record))
            with self.assertRaises(ValueError):
                verified(file,dict(index=rp.identifier(data),clip='a',arm='baseline'))
