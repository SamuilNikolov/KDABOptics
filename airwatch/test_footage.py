import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from optics import lens_from_record
from . import footage as film
from .footage_score import LABELS,iou,negative,score
from .sky_proposal import propose


class ReplayTests(unittest.TestCase):
    def test_nominal_lens(self):
        meta = film.sensor(1920,1080,12.,.42)
        self.assertEqual(set(meta),{'edge','time_s','settled','seek_stamp','cameras'})
        self.assertEqual(lens_from_record(meta,0,True).spec['principal_px'],[959.5,539.5])
        with self.assertRaises(ValueError):
            film.sensor(480,640,10.,0.)

    def test_time_rejection(self):
        for values in ([],[0.,0.],[1.,0.],[0.,float('nan')]):
            data = dict(frames=[dict(best_effort_timestamp_time=x) for x in values])
            with patch.object(film.subprocess,'check_output',return_value=json.dumps(data)):
                with self.assertRaises(ValueError):
                    film.timestamps(Path(__file__))

    def test_replay(self):
        times = []
        class Reader:
            epochs = 1
            name = 'stub'
            def __init__(self,profile):
                pass
            def step(self,meta,image):
                times.append(meta['time_s'])
                return []
        with tempfile.TemporaryDirectory() as root:
            out = Path(root)/'private.jsonl'
            with patch.object(film,'timestamps',return_value=np.array([2.,2.08,2.25])), \
                 patch.object(film.cv2,'VideoCapture') as factory:
                cap = factory.return_value
                cap.grab.side_effect = [True,True,True,False]
                cap.retrieve.return_value = (True,np.zeros((10,20,3),np.uint8))
                info = film.replay(Path(__file__),out,stride=2,factory=Reader)
                self.assertEqual(times,[0.,.25])
                self.assertEqual(info['sampled'],2)
                self.assertEqual(json.loads(out.read_text().splitlines()[1])['pts_s'],2.25)
                cap.release.assert_called_once()
                with self.assertRaises(ValueError):
                    film.replay(Path(__file__),out,factory=Reader)

    def test_sparse(self):
        labels = {0:('a','C172P',(0,0,10,10))}
        target = dict(model='DA62',box=[0,0,10,10])
        row = dict(frame=0,detections=[target,dict(target,model='C172P')])
        stats = score([row],labels)['a']
        self.assertEqual((stats['wrong'],stats['unmatched_typed'],stats['localized']),(1,1,1))
        for records in ([],[row,row]):
            with self.assertRaises(ValueError):
                score(records,labels)
        for labels in LABELS.values():
            for _,_,box in labels.values():
                self.assertEqual(iou(box,box),1.)

    def test_negative(self):
        rows = [dict(frame=30,detections=[{},{}]),dict(frame=120,detections=[])]
        self.assertEqual(negative(rows,(30,120))['negative'],
                         dict(frames=2,frames_with_rows=1,unmatched=2))
        for bad in (rows[:1],rows+rows):
            with self.assertRaises(ValueError):
                negative(bad,(30,120))

    def test_proposals(self):
        img = np.full((300,600,3),140,np.uint8)
        self.assertEqual(propose(img),[])
        cv2.rectangle(img,(250,140),(350,160),(20,20,20),-1)
        for strict in (False,True):
            choices = propose(img,strict)
            self.assertEqual(len(choices),1)
            self.assertIsNone(choices[0]['model'])
        img[110:190,:150:5] = 0
        self.assertEqual(propose(img,True),[])

    def test_treeline(self):
        # A clean wing bar with a tall centre, clutter underneath.
        img = np.full((260,400,3),175,np.uint8)
        cv2.rectangle(img,(110,110),(290,114),(25,25,25),-1)
        cv2.ellipse(img,(200,112),(27,20),0,0,360,(40,40,40),-1)
        img[145:240,::5] = 0
        self.assertEqual(propose(img,strict=True),[])
        rows = propose(img,treeline=True)
        self.assertEqual(len(rows),1)
        self.assertIsNone(rows[0]['model'])
        img[30:80,::5] = 0
        self.assertEqual(propose(img,treeline=True),[])
