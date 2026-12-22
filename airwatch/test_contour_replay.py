"""Controlled comparison tests with artificial training receipts and no footage."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import contour_replay as study


class ContourReplayTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        context = patch.object(study,'ROOT',self.root)
        context.start()
        self.addCleanup(context.stop)
        for key in study.FIXED:
            path = self.root/key
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(key.encode())
        for i,arm in enumerate(study.ARMS):
            path = self.root/('Toy'+arm)
            path.mkdir()
            (path/'mask.onnx').write_bytes(arm.encode())
            meta = dict(experiment='Toy',groups=study.TRAIN,modes=study.MODES,policy='paired_edge',
                        kind='segment',pairs_per_batch=16,epochs=1,consistency=i,history=[dict(loss=i)],
                        mask_sha256=sha256(arm.encode()).hexdigest(),batch_sha256='2'*64,
                        initial_sha256='3'*64,seed=811,
                        clips=[g+'_'+m+'/'+k for g in study.TRAIN for m in study.MODES for k in study.MODELS])
            (path/'segment.json').write_text(json.dumps(meta),encoding='utf8')

    def test_shared_training_recipe(self):
        self.assertEqual(study.recipes('Toy')['models']['Contour']['consistency'],1)
        path = self.root/'ToyContour/segment.json'
        recipe = study.read(path)
        for k,v in [('batch_sha256','9'*64),('initial_sha256','7'*64),('seed',812),
                    ('mask_sha256','5'*64),('consistency',0),('groups',['WX_Heavy']),
                    ('clips',recipe['clips'][:-1]),('history',[])]:
            path.write_text(json.dumps(dict(recipe,**{k:v})),encoding='utf8')
            with self.assertRaises(ValueError,msg=k):
                study.recipes('Toy')

    def test_paired_settings(self):
        manifest = study.recipes('Toy')
        cfg = []
        weights = [dict(sha256=manifest['fixed'][k]) for k in study.FIXED]
        for arm in study.ARMS:
            cfg.append(dict(segment=manifest['models'][arm],weights=weights[0],outline=weights[1],
                            pair=weights[2:],history=6))
        original = deepcopy(cfg)
        study.check_settings(cfg,manifest)
        self.assertEqual(cfg,original)
        for change in ({'segment':cfg[0]['segment']},{'outline':weights[2]},{'history':3}):
            with self.assertRaises(ValueError):
                study.check_settings([cfg[0],dict(cfg[1],**change)],manifest)

    def test_arguments_are_paired_and_development_only(self):
        tasks = list(study.jobs('Toy'))
        self.assertEqual(len(tasks),8)
        for a,b in zip(tasks[::2][:2],tasks[1::2][:2]):
            self.assertEqual(a[1],b[1])
            left,right = [args[1:].copy() for _,_,args in (a,b)]
            for items in (left,right):
                items[items.index('--segment')+1] = 'primary'
            self.assertEqual(left,right)
        for label,module,args in tasks:
            if module=='score':
                self.assertEqual(args[args.index('--groups')+1:args.index('--stride')],list(study.GROUPS))
            if module!='track_audit':
                self.assertIn('--sustain',args)
                model = Path(args[args.index('--segment')+1])
                self.assertTrue(label.startswith(model.parent.name))
                self.assertNotIn('--motion-scale',args)
                self.assertNotIn('--centerline',args)

    def test_publication_counts_keep_silent_tracks(self):
        from .material_trials import COATS
        from .motion_delta import paired_results
        tracks,paths,counts = {},{},{}
        for coat in COATS:
            key = 'DA42','landing',coat
            paths[key] = self.root/(coat+'.json')
            box = dict(track=3,center_px=[10,10],anchor_px=[10,10],width_px=100,
                       height_px=11,ray_enu=[1,0,0])
            paths[key].write_text(json.dumps([dict(frame=i,t=float(i),observations=[box])
                                              for i in (0,1)]),encoding='utf8')
            tracks['DA42','landing','published',coat] = [(0.,3,'DA42'),(1.,3,'')]
            counts[key] = dict(correct=1,wrong=0,missed=0,abstained=1)
        variant = deepcopy(tracks)
        variant['DA42','landing','published','blue'] = [(0.,3,'DA62'),(1.,3,'DA42')]
        other = deepcopy(counts)
        other['DA42','landing','blue'].update(wrong=1,abstained=0)
        total,by_clip = paired_results(({},tracks,paths,counts),({},variant,paths,other),dict(experiment='Toy'))
        row, = total
        self.assertEqual((row['gained'],row['lost'],row['new_errors']),(1,1,1))
        self.assertEqual((row['base_all_correct'],row['variant_all_correct']),(1,0))
        self.assertEqual((row['base_abstained'],row['variant_abstained']),(5,4))
        self.assertEqual((row['observations'],len(by_clip)),(10,5))
