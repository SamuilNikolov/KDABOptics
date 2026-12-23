from copy import deepcopy
from datetime import timedelta
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from . import gate_camera as study,gate_camera_report as report,check_gate_camera as check
from .gap_evidence import Packet
from .historical_pair import Linked
from . import camera_batch,weather_campaign


def empty():
    return {c:{a:dict(ready=36,methods={m:dict(early=False,first=None) for m in study.METHODS})
               for a in study.ASSOCIATIONS} for c in study.CASES}


def first():
    return dict(time=1.3,source='jump',quality='verified',support='history_only',count=4,age=1.1,
                competed=False,target=[25.,0.],value=[24.,0.],error=1.,aligned=True)


class CameraGateTests(unittest.TestCase):
    def test_no_duplicate_or_premature_camera_run(self):
        with TemporaryDirectory() as tmp,patch.object(weather_campaign,'LOGS',Path(tmp)/'locks'), \
                patch.object(camera_batch,'ready',return_value=True),patch.object(camera_batch,'sequential') as go:
            root = Path(tmp)
            until = camera_batch.now()+timedelta(minutes=1)
            with self.assertRaises(ValueError):
                camera_batch.batch(root,until)
            (root/'Camera905.out').touch()
            with self.assertRaises(FileExistsError):
                camera_batch.batch(root,until)
            go.assert_not_called()

    def test_paired_reset(self):
        s = dict(clip='dev',profile='reset_switch',seed=4)
        time = np.arange(80)/5
        def source(*a):
            return [time,time,None,None,None,None,np.ones((80,3))]
        with patch.object(study.base,'measurements',side_effect=source):
            a = study.measurements(None,None,s)[6]
            b = study.measurements(None,None,s)[6]
            other = study.measurements(None,None,dict(s,seed=3))[6]
        np.testing.assert_array_equal(a,b)
        self.assertTrue((a[:35]==1.).all())
        self.assertFalse(np.array_equal(a[35:],other[35:]))

    def test_ambiguity_and_missing_fit(self):
        data = empty()
        r = data['side25']['historical']['methods']
        r['gate']['first'] = dict(first(),competed=True,support='competing')
        r['linked']['first'] = dict(first(),value=None,error=None,aligned=False)
        study.validate(None,data)
        a,_ = report.score(data,'side25','historical','gate')
        self.assertTrue(a['competed_accurate'])
        self.assertTrue(a['recent_accurate'])
        b,_ = report.score(data,'side25','historical','linked')
        self.assertTrue(b['unfitted'])
        self.assertTrue(b['raw'])
        r['gate']['first']['quality'] = 'wrong'
        x,v = report.score(data,'side25','historical','gate')
        self.assertTrue(x['unverified'])
        self.assertIsNone(v)
        r['gate']['first']['value'] = [-24.,0.]
        with self.assertRaisesRegex(ValueError,'optical error'):
            study.validate(None,data)

    def test_first_response_cannot_be_replaced(self):
        frames = [dict(t=t,observations=[dict(track=1)]) for t in (0.,7.05,7.25)]
        clip = dict(optical=frames,actor='C',targets=[['C'],['C'],['C']])
        state = [np.array([0.,7.04,7.24])]*2+[np.zeros((3,3))]*2+[np.array([[0.,1.,0.]]*3),
                np.array([[1.,0.,0.]]*3)]
        observations = []
        for i,t in enumerate(state[1]):
            p = Packet(t,frames[i]['t'],None,i,frames[i]['observations'][0],1)
            link = Linked(p,'history_only',0,4,.2,None)
            entry = dict(gate=('jump',[17. if i==1 else 25.,0.])) if i else {}
            observations.append((link,True,entry))
        delta = np.array([[0.,0.,0.],[25.,0.,0.],[25.,0.,0.]])
        result = study.audit(clip,state,'side25',delta,observations)
        self.assertEqual(result['methods']['gate']['first']['error'],8.)
        clip['targets'][0] = ['other']
        result = study.audit(clip,state,'side25',delta,observations)
        self.assertEqual(result['methods']['gate']['first']['quality'],'wrong')

    def test_paired_table_inventory(self):
        clips = [f'WX_{w}_{f}_{a}' for w,f,a in product(
            ['Heavy','ReserveLight','ReserveSquall'],['departure','landing'],
            ['C172P','DA42','DA62','A320neo','B739']) if w!='Heavy' or a.startswith('DA')]
        silent = empty()
        sample = deepcopy(silent)
        sample['side25']['historical']['methods']['gate']['first'] = dict(first(),competed=True)
        jobs = ((dict(clip=c,profile=p,seed=i),sample if i==0 else silent)
                for c,p,i in product(clips,study.PROFILES,range(12)))
        table = list(report.panels(jobs))
        index = check.reconcile(table,clips)
        r = index['all','quick','side25','historical','gate']
        self.assertEqual((r['accurate_ordinary_gained'],r['accurate_linked_gained'],r['silent']),(24,24,264))
        table[0]['silent'] += 1
        with self.assertRaises(ValueError):
            check.reconcile(table,clips)
