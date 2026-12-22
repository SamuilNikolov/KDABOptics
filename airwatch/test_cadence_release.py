"""Validate filter settings independently of measured replay rates and appearance."""
from contextlib import redirect_stdout,redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from . import material_cadence as cadence
from .demand_delta import conditions,compare
from .recordings import read
from .test_motion_vote import obs


OPTIONS = ['--demand-fallback','--clutter-check','--motion-support','.5',
           '--min-msl-m','0','--frame-margin','.1','--outline-coverage','.5',
           '--release-policy','half_rate','--history','6','--startup-margin']
RELEASE = dict(demand_fallback=True,motion_support=.5,min_msl_m=0.,frame_margin=.1,
               outline_coverage=.5,release_policy='half_rate')


class CadenceReleaseTests(unittest.TestCase):
    def test_variant_settings_guard(self):
        a = dict(sweep='slow_search',backend='cpu',pair_head='outline')
        conditions(a,dict(a,**RELEASE))
        conditions(a,dict(a,**{k:str(v) for k,v in RELEASE.items()}),weather=True)
        for key,value in [('backend','opencv'),('motion_support',.25),('outline_coverage',None),
                          ('demand_fallback',False),('min_msl_m',None)]:
            trial = dict(a,**RELEASE)
            trial[key] = value
            with self.assertRaises(ValueError):
                conditions(a,trial)
        with self.assertRaises(ValueError):
            conditions(a,dict(a,**{k:str(v) for k,v in RELEASE.items()},residual_fallback='True'),weather=True)

    def test_matches_misses_and_abstentions(self):
        def frame(*observations):
            return [dict(frame=0,t=0.,observations=observations)]
        a = dict(obs(confirmed=False),clutter_check=None)
        b = dict(obs(),clutter_check=None)
        c = dict(obs('DA62'),track=3,clutter_check=None)
        links = [dict(frame=0,track=2,reference='DA42',match='target',visual=None),
                 dict(frame=0,track=3,reference='DA62',match='secondary',visual='DA62')]
        projected = {(0,'DA42'):40.,(0,'DA62'):40.,(0,'C172P'):90.}
        lens = SimpleNamespace(w=120,h=100)
        def audit(trial):
            return compare(frame(a,c),frame(b,c),frame(trial,dict(c,motion_support=1.)),
                           lens,'DA42',projected,links)
        records,changes = audit(dict(a,motion_support=.9))
        self.assertEqual([r['target_correct'] for r in records],[0,1,0,0])
        self.assertEqual([r['target_lost'] for r in records],[1,0,1,1])
        self.assertEqual([r['secondary_missed'] for r in records],[1,1,1,1])
        self.assertEqual(records[-1]['target_abstained'],1)
        self.assertEqual(len(changes),3)
        for sparse,sustained in ((True,True),(True,False),(False,True)):
            records,_ = audit(dict(b,motion_support=.8,residual_fallback=sparse,sustained=sustained))
            self.assertEqual(records[-2]['target_correct'],1)
            self.assertEqual(records[-1]['target_correct'],int(not (sparse and sustained)))
            self.assertEqual(records[-1]['target_metrics'],int(not (sparse and sustained)))
        with self.assertRaises(ValueError):
            audit(dict(b,motion_support=.2))
        with self.assertRaises(ValueError):
            audit(dict(b,motion_support=.9,center_px=[60.,55.]))
        del projected[0,'DA62']
        with self.assertRaises(ValueError):
            audit(dict(b,motion_support=1.))

    def test_invalid_before_loading_any_images(self):
        for args in (['--motion-support','.5'],['--motion-support','0','--clutter-check'],
                     ['--guard-demand'],['--guard-demand','--demand-fallback'],
                     ['--min-msl-m','nan'],['--frame-margin','.7'],['--outline-coverage','-1'],
                     ['--demand-fallback'],['--release-policy','recent'],
                     ['--demand-fallback','--selective-fallback']):
            with patch('sys.argv',['cadence','--check',*args]),redirect_stderr(StringIO()), \
                 self.assertRaises(SystemExit) as result:
                cadence.main()
            self.assertEqual(result.exception.code,2)

    def test_settings_legacy_and_processed(self):
        self.assertEqual(cadence.release_settings(SimpleNamespace()),{})
        self.assertEqual(cadence.release_settings(SimpleNamespace(frame_margin=0.,demand_fallback=False)),
                         dict(frame_margin=0.))
        with TemporaryDirectory() as work:
            root = Path(work)
            part = root/'local.onnx'
            part.write_bytes(b'test fixture')
            model = str(part)
            command = ['--weights',model,'--segment',model,'--outline',model,'--pair',model,model,
                       '--sweep','slow_search','--actors','DA42','--phases','landing',
                       '--stepped','--edge','1920','--skew-ms','2','--hz','30']
            grid = np.arange(540)/30
            projection = [SimpleNamespace(path=root/k) for k in cadence.COATS]
            prepared = projection,grid,np.tile(np.arange(540),(5,1)),np.tile(grid,(5,1)),540
            results = [dict(frame=i,candidate='DA42',found=True,visual_identified=True) for i in range(540)]
            for name,extra,expected in [('old',[],{}),('new',OPTIONS,RELEASE)]:
                timing = dict(ms50=12,ms95=24,ms99=33,timed_frames=540,over_30hz_budget=2)
                if extra:
                    timing['backup_samples'] = 41
                with patch('sys.argv',['cadence',name,*command,*extra]),patch.object(cadence,'ROOT',root), \
                     patch.object(cadence,'prepare',return_value=prepared),patch.object(cadence,'Network'), \
                     patch.object(cadence.cv2,'setNumThreads'),redirect_stdout(StringIO()), \
                     patch.object(cadence,'assess',return_value=(timing,results)) as apply:
                    cadence.main()
                params = read(root/name/'params.json')
                self.assertEqual({k:params[k] for k in cadence.RELEASE_SETTINGS if k in params},expected)
                self.assertEqual(apply.call_count,5)
                for call in apply.call_args_list:
                    self.assertEqual({k:call.kwargs[k] for k in cadence.RELEASE_SETTINGS if k in call.kwargs},expected)
                    self.assertEqual(len(call.kwargs['exposures']),540)
                header = (root/name/'matched.csv').read_text().splitlines()[0].split(',')
                self.assertEqual('backup_samples' in header,bool(extra))
                self.assertEqual('ms50' in header,bool(extra))
