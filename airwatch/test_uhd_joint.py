"""Ensure joint timing replays stay separated from downstream reference data."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from .uhd_joint import ARMS,arm_scores,replay,timing
from .run import main as analyze


class JointTests(unittest.TestCase):
    def test_cli_options(self):
        args = ['airwatch.run','--source','clip.mov','--normalize','--sweep','rank',
                '--anchor-mode','native','--outline-sampling','grid']
        with patch('sys.argv',args),patch('sys.stderr'),self.assertRaises(SystemExit):
            analyze()
        with patch('sys.argv',args+['--pair','mask.onnx','head.onnx']),patch('airwatch.run.run') as run:
            analyze()
            parsed = run.call_args.args[0]
            self.assertEqual((parsed.anchor_mode,parsed.outline_sampling),('native','grid'))
        with patch('sys.argv',args[:3]+['--anchor-mode','control']),patch('sys.stderr'),self.assertRaises(SystemExit):
            analyze()

    def test_one_decode_and_order(self):
        calls = []
        images = [np.full((1,1),i) for i in range(4)]
        class Engine:
            def __init__(self,name):
                self.name = name
            def step(self,frames,t):
                calls.append((self.name,int(frames[0][0,0]),t))
                return [self.name]
        rec = SimpleNamespace(scene=np.arange(4)/30,frames=lambda single_decoder:enumerate(images),
                              crop=lambda image:image)
        result,clock = replay(rec,{name:Engine(name) for name in ARMS})
        self.assertEqual(calls,[(name,i,i/30) for i in range(4) for name in (ARMS if i%2==0 else ARMS[::-1])])
        for name in ARMS:
            self.assertEqual([r['observations'] for r in result[name]],[[name]]*4)
        self.assertEqual(len(list(timing(clock))),6)

    def test_serial_deadlines(self):
        clock = [dict(first=k,baseline_ms=12.,joint_ms=25.,decode_ms=10.) for k in ARMS]
        a,b = list(timing(clock))[:2]
        self.assertEqual((a['serial_over_budget'],b['serial_over_budget'],b['compute_over_budget']),(0,2,0))
        clock[-1]['decode_ms'] = -1
        with self.assertRaises(ValueError):
            list(timing(clock))

    def test_reference_checks(self):
        rec = SimpleNamespace(scene=[0.,1/30])
        frames = [dict(observations=[{}]),dict(observations=[])]
        labels = [dict(frame=0,other_tracks='0',found='True',prediction='DA42'),
                  dict(frame=1,other_tracks='0',found='False',prediction='')]
        bearings = [dict(labels[0],angle='.01'),dict(labels[1],angle='')]
        answers = [(0,0.,'DA42'),(1,1/30,'')]
        with patch('airwatch.uhd_joint.measure',return_value=(np.array([.01,np.nan]),answers)):
            result = arm_scores(rec,{'model':'DA42'},frames,labels,bearings)
            self.assertEqual((result['correct'],result['missed'],result['angle_deg95']),(1,1,.01))
            bearings[0]['angle'] = '.02'
            with self.assertRaisesRegex(ValueError,'angular'):
                arm_scores(rec,{},frames,labels,bearings)
            bearings[1]['found'] = 'True'
            with self.assertRaisesRegex(ValueError,'track counts'):
                arm_scores(rec,{},frames,labels,bearings)
