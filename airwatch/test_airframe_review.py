import unittest
from unittest.mock import patch

import numpy as np

from .airframe_review import crop,decision,family,group_scores
from .airport_transfer import fit,group,infer,training_indices
from .review_eval import summary
from .gradient_replay import Corroborate
from .shape_check import shape_label


class ReviewTests(unittest.TestCase):
    def test_motion_check_warmup_and_veto(self):
        history = [(i/10,np.full((14,14),i,dtype='u1')) for i in range(8)]
        box = (1,1,13,13)
        self.assertEqual(shape_label(history[:2],None,box),'')
        self.assertEqual(shape_label(history,None,None),'')
        with patch('airwatch.shape_check.silhouette_scores') as predict:
            for label,expected in [('A320neo','A320 family'),('B739','737'),('DA42',''),(None,'')]:
                with patch('airwatch.shape_check.winner',return_value=label):
                    self.assertEqual(shape_label(history,None,box),expected)
                gray,delta = predict.call_args.args[1]
                self.assertTrue(np.all(delta==2))
                self.assertTrue(np.all(gray==7))

    def test_recent_votes_cannot_bridge_a_gap(self):
        votes = Corroborate()
        box = (0,0,10,10)
        for i in range(5):
            single,recent,strict = votes.step(i/10,box,'737',.18)
            self.assertEqual(single,'737')
            self.assertEqual(bool(recent),i>=2)
            self.assertEqual(bool(strict),i==4)
        self.assertEqual(votes.step(.5,box,'737',.09),('','',''))
        self.assertEqual(votes.step(.6,None,'',0),('','',''))
        self.assertEqual(votes.step(.7,box,'737',.18),('737','',''))
        votes.step(.8,box,'737',.18)
        self.assertEqual(votes.step(1.3,box,'737',.18),('737','',''))
        votes.step(1.4,box,'737',.18)
        self.assertEqual(votes.step(1.5,(20,20,30,30),'737',.18),('737','',''))
        with self.assertRaises(ValueError):
            votes.step(1.5,box,'737',.18)

    def test_pooled_family(self):
        scores = group_scores([.27,.25,.21,.27],['737-200','737-800','A320','A330-200'])
        self.assertEqual(decision(scores),'737')
        self.assertIsNone(decision({'737':.51,'A320 family':.49}))
        self.assertEqual(family('A321'),'A320 family')
        self.assertEqual(family('Cessna 172'),'Cessna 172')
        self.assertEqual(family('A300B4'),'A300B4')
        for p in ([1.1,-.1],[1.,1.],[.1,np.nan]):
            with self.assertRaises(ValueError):
                group_scores(p,['A320','737-900'])

    def test_pixel_contract(self):
        frame = np.full((60,90,3),[11,42,240],dtype='uint8')
        box = (0,10,88,60)
        self.assertEqual(crop(frame,box,224,'rgb')[0,0].tolist(),[240,42,11])
        for mode in ('mono','contrast'):
            output = crop(frame,box,140,mode)
            self.assertEqual(output.shape,(140,140,3))
            self.assertTrue(np.all(output==output[:,:,:1]))
        for bad in ((0,0,0,5),(0,-1,30,20),(0,0,91,40)):
            with self.assertRaises(ValueError):
                crop(frame,bad,224,'mono')

    def test_airport_split(self):
        rows = [dict(clip=c,located=1) for c in ('pdx','delta','b739','bhx','bbu','eko','wet0')]
        rows.append(dict(clip='bre',located=0))
        self.assertEqual(training_indices(rows,group('b739')),[3,4,5])
        features = dict(zip((3,4,5),np.eye(3)))
        trained = fit(rows,features,'portland')
        for i,name in enumerate(('737','A320 family','other')):
            label,gap = infer(trained,features[3+i])
            self.assertEqual(label,name)
            self.assertGreater(gap,.25)
        with self.assertRaises(ValueError):
            fit(rows[:4],features,'portland')

    def test_counts(self):
        checks = [dict(clip='bbu',mode='mono',side=224,expected='A320 family',
                       box=b,located=l,released=guess,top=guess,ms=1. if b else '')
                  for b,l,guess in [(1,1,'A320 family'),(1,1,'737'),(1,1,''),(1,0,'737'),(0,0,'')]]
        out = next(summary(checks))
        self.assertEqual([out[k] for k in ('checks','located','agree','wrong','withheld','other_box','other_typed')],
                         [5,3,1,1,1,1,1])
