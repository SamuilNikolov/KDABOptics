from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from . import development_pair as pair
from .landing_window import replay,summarize,history,cohorts,FAMILIES
from .score import table


class DevelopmentPairTests(TestCase):
    def test_cohorts_separate_failure_selection_from_repeats(self):
        samples = {i:('wrong','DA42',.01) for i in range(166,232)}
        rows = [r for name in (*FAMILIES,'Broad','guarded') for seed in (811,814,815)
                for r in summarize(name,seed,samples)]
        data = list(cohorts(rows,[811,814,815]))
        first,second = [r for r in data if r['method']=='Broad' and r['window']=='failure']
        self.assertEqual((first['n'],second['n'],second['all_DA42_runs']),(22,44,2))
        for bad in [rows[1:],rows+[rows[0]],[dict(rows[0],called_DA42=23),*rows[1:]]]:
            with self.assertRaises(ValueError):
                list(cohorts(bad,[811,814,815]))

    def test_development_manifest_separate_from_reserve(self):
        with TemporaryDirectory() as temp:
            store = Path(temp)
            def development(group,phase):
                self.assertEqual(group,'WX_Heavy')
                return [store/(group+'_'+phase)/a for a in pair.MODELS]
            with patch.object(pair,'STORE',store),patch.object(pair,'clips',side_effect=development),\
                    patch.object(pair,'protocol',return_value={'design':{}}),\
                    patch.object(pair,'digest',return_value='fixed'),\
                    patch.object(pair,'read',side_effect=lambda p:dict(actor=p.parent.name)):
                plan,index = pair.manifest()
                self.assertTrue(plan['development_only'])
                self.assertEqual(plan['design']['conditions'],['WX_Heavy'])
                self.assertEqual(len(index['clips']),10)
                self.assertEqual(index['protocol'],pair.identifier(plan))
                self.assertTrue(all(k.startswith('WX_Heavy_') for k in index['clips']))

    def test_changed_input_blocks_resume(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)/'sample'
            with patch.object(pair,'manifest',return_value=({'version':1},{'digest':'go'})):
                pair.bind(path,True)
                pair.bind(path)
            with patch.object(pair,'manifest',return_value=({'version':1},{'digest':'stop'})):
                with self.assertRaisesRegex(ValueError,'different'):
                    pair.bind(path,True)

    def test_window_boundaries_and_outcomes(self):
        data = {i:('correct','DA62',.01) for i in range(166,232)}
        data[188] = ('wrong','DA42',.03)
        data[189] = ('missed',None,np.nan)
        data[209] = ('abstained',None,.02)
        before,failure,after = summarize('test',811,data)
        self.assertEqual((before['correct'],after['correct']),(22,22))
        self.assertEqual([failure[k] for k in ('correct','called_DA42','missed','abstained')],[19,1,1,1])
        del data[209]
        with self.assertRaisesRegex(ValueError,'incomplete'):
            list(summarize('test',811,data))

    def test_replay_uses_nearest_bearing_and_strict_quarter_width(self):
        rec = SimpleNamespace(scene=np.arange(3.),lenses=[SimpleNamespace(eye=np.zeros(3))])
        gt = dict(center=np.zeros((3,2)),visible=[True]*3,size=np.full((3,2),100.),
                  state=np.array([[1.,0.,0.]]*3))
        def obs(x,label):
            return dict(center_px=[x,0.],ray_enu=[1,0,0],model=label,visual_model=label)
        frames = [dict(frame=i,t=float(i),observations=items) for i,items in enumerate(
            [[obs(25,'DA62')],[obs(20,'DA62'),obs(10,'DA42')],[obs(12,None)]])]
        decisions = replay(frames,rec,gt)
        self.assertEqual([row[0] for row in decisions.values()],['missed','wrong','abstained'])
        self.assertEqual(decisions[1][2],0.)
        frames[1]['observations'][1]['model'] = 'DA62'
        with self.assertRaisesRegex(ValueError,'unexpected'):
            replay(frames,rec,gt)

    def test_historical_duplicate_rejected(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            row = dict(clip='a_b',frame=1,found=False,angle='',prediction='',visual_identified='',visual_correct='')
            table(path/'frames.csv',[row,row])
            with self.assertRaisesRegex(ValueError,'duplicate'):
                history(path,'a/b',{},[1])
