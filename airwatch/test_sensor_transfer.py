"""Replay pairing and pooling checks without accessing the training corpus."""
from copy import deepcopy
from itertools import product
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from .material_trials import AIRFRAMES,COATS,PASSES
from .sensor_transfer import audit_frames,bearings,report,validate


def config(joint=False):
    p = dict(name='baseline',actors=list(AIRFRAMES),phases=list(PASSES),normalize=True,
             edge=1920,reference_gates=True,sweep='rank',pair=['mask','head'],
             crop_mode='polarity',history=6.)
    if joint:
        p.update(name='joint',anchor_mode='native',outline_sampling='grid')
    return p


def observation(track,label):
    return dict(track=track,visual_model=label,center_px=[4.,5.],width_px=12.,height_px=4.,
                anchor_px=[5.,4.])


class TransferTests(unittest.TestCase):
    def test_frozen_models(self):
        validate(config(),config(True))
        for change in (dict(history=3.),dict(outline_sampling='point'),dict(normalize=False),
                       dict(pair=['mask','other']),dict(actors=['DA42']),dict(edge=1280)):
            with self.assertRaises(ValueError):
                validate(config(),dict(config(True),**change))

    def test_every_box_including_other_tracks(self):
        original = [dict(frame=0,t=2.,observations=[observation(1,'DA42'),observation(2,None)])]
        primary = [dict(tick=2.,track=1)]
        edited = deepcopy(original)
        a,b = edited[0]['observations']
        a['anchor_px'][1] += 1.
        a['visual_model'] = None
        b['visual_model'] = 'DA62'
        audit = audit_frames(original,edited,primary)
        self.assertEqual((audit['other'],audit['other_variant_calls'],audit['other_decision_changes']),(1,1,1))
        for key,value in [('width_px',11.),('track',1),('center_px',[5.,5.]),('rechecked',True)]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                audit_frames(original,[dict(edited[0],observations=[a,dict(b,**{key:value})])],primary)
        with self.assertRaises(ValueError):
            audit_frames(original,edited,[dict(tick=2.,track=3)])

    def test_missing_bearings_and_ties(self):
        r = bearings([.1,np.nan,.2,.5],[.1,np.nan,.3,.1])
        self.assertEqual((r['localized'],r['improved'],r['worsened']),(3,1,1))
        self.assertEqual(r['variant_deg50'],.1)
        for bad in ([np.nan,.3],[.1,-1],[.1,np.inf],[]):
            with self.assertRaises(ValueError):
                bearings([.1,.2],bad)

    def test_all_finishes_and_ticks(self):
        keys = list(product(AIRFRAMES,PASSES,COATS))
        def stream(folder,normalized):
            self.assertTrue(normalized)
            joint = folder.name=='joint'
            for a,p,c in keys:
                accepted = joint or c!='blue'
                stats = dict(correct=539*accepted,wrong=0,abstained=539*(not accepted),
                             missed=1,withheld_candidate_wrong=0)
                samples = [dict(tick=0.,track=None,prediction='')]
                samples += [dict(tick=i/30,track=1,prediction=a if accepted else '',
                                 angle_deg=.02 if joint else .03) for i in range(1,540)]
                yield dict(actor=a,phase=p,coat=c),stats,samples
        def read(path):
            if path.name=='params.json':
                return config(path.parent.name=='joint')
            return [dict(frame=i,t=i/30,observations=[observation(1,None)] if i else [])
                    for i in range(540)]
        times = {key:dict(ms95=21.,over_budget=9) for key in keys}
        with patch('airwatch.sensor_transfer.read',side_effect=read),\
             patch('airwatch.sensor_transfer.study',side_effect=stream),\
             patch('airwatch.sensor_transfer.timing',return_value=times):
            row,groups,clips = report(Path('baseline'),Path('joint'))
        self.assertEqual((len(groups),len(clips),row['exposures'],row['missed']),(4,20,10800,20))
        self.assertEqual((row['gained'],row['lost'],row['variant_all_correct']),(2156,0,2156))
        self.assertEqual((row['base_all_correct'],row['improved'],row['other']),(0,10780,0))
        self.assertEqual((row['base_over_budget'],row['variant_deg95']),(180,.02))
