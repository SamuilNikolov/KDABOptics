import csv
from contextlib import closing
from pathlib import Path
import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from . import projective_audit as audit
from .projective_replay import projection_change,order,MODES
from .projective_summary import optical

LENS=SimpleNamespace(f=6200.,center=np.array([639.5,359.5]),w=1280,h=720)


def sample(slot,mode='oracle',dx=0.):
    h=projection_change(LENS,slot)
    m=h.copy()
    m[0]+=dx*m[2]
    return dict(slot=slot,applied=h.tolist(),estimate=m.tolist(),
                seconds_b=[.003,.004,.009],registration_s=.002,available=True,
                max_px=abs(dx),rms_px=abs(dx),status='reported' if mode=='oracle' else 'ok',views=[[],[]])


class ProjectiveTests(unittest.TestCase):
    def test_control_and_check(self):
        q=audit.grids(LENS)[1]
        self.assertEqual(q.shape,(196,2))
        for i in (0,45,190,336,479):
            self.assertEqual(audit.measure(LENS,'oracle',sample(i),q),0.)
            self.assertAlmostEqual(audit.measure(LENS,'similarity',sample(i,'similarity',3.),q),3.)
        for changes in [dict(registration_s=.006),dict(seconds_b=[.002,.004,.001]),
                        dict(applied=np.eye(3)),dict(estimate=None),dict(max_px=10.)]:
            with self.assertRaises(ValueError):
                audit.measure(LENS,'oracle',dict(sample(112),**changes),q)
        missing=dict(sample(221),status='sparse',estimate=None,available=False,max_px=None,rms_px=None)
        self.assertIsNone(audit.measure(LENS,'similarity',missing,q))
        with self.assertRaises(ValueError):
            audit.measure(LENS,'similarity',dict(missing,views=[[],[{}]]),q)

    def test_missing_frames_and_queue_carry(self):
        r=[sample(i) for i in [0,1,3]]
        r[0]['seconds_b']=[.01,.03,.05]
        r[2]['available']=False
        data=dict(samples=r,cameras={},summary=dict(edge=1280))
        with closing(sqlite3.connect(':memory:')) as db,patch.object(audit,'lens_from_record',return_value=LENS):
            db.executescript(audit.DDL+audit.AUX+audit.EXTRA)
            audit.frames(db,'a','oracle',data,data)
            self.assertEqual(list(db.execute('SELECT reason,count(*) FROM slots GROUP BY reason ORDER BY 1')),
                             [('crop',1),('no_image',477),('ready',2)])
            rows=list(db.execute('SELECT queue_s,finish_s FROM warps ORDER BY slot'))
            np.testing.assert_allclose(rows,[(0.,.05),(.05-1/30,.059),(0.,.109)])
            other=dict(data,samples=[dict(r[0],views=[[{}],[]])]+r[1:])
            with self.assertRaises(ValueError):
                audit.frames(db,'b','oracle',data,other)

    def test_same_passage_controls(self):
        data=list(order(range(15)))
        self.assertEqual(len(data),45)
        for i in range(3):
            for mode in MODES:
                self.assertEqual(sum(m==mode for _,m in data[i::3]),5)
        base=dict(aircraft='A',along_m=-1.,vertical_m=.1,speed_mps=.3,t_s=8.,status='supported')
        rows={i:dict(base,vote=v) for i,v in enumerate(['A',None,'B'])}
        b=dict(rows)
        b[0]=dict(base,status='missing')
        result=optical({},rows,b)
        self.assertEqual([result[k] for k in ('paired','gained','wrong','correct','abstained')],[2,1,1,1,1])
        with self.assertRaises(ValueError):
            optical({},rows,{1:b[1]})

    def test_scheduled_totals(self):
        root=Path(__file__).resolve().parents[1]/'docs/metrics'
        for suffix in ('frames','positions','radio'):
            with (root/('projective_'+suffix+'.csv')).open() as f:
                rows=list(csv.DictReader(f))
            records={(r['sky'],r['mode'],r.get('policy')):r for r in rows}
            self.assertEqual(len(records),12 if suffix=='frames' else 48)
            for (sky,m,p),r in records.items():
                n=15 if sky=='all' else 5
                def num(k):
                    return int(r[k])
                if p is None:
                    self.assertEqual(n*480,sum(map(num,['ready','unregistered','no_image','crop'])))
                    self.assertEqual(num('fitted'),num('ready')+num('crop'))
                    self.assertLessEqual(num('within_one')+num('over_three'),num('fitted'))
                    self.assertLessEqual(num('service_over_frame'),num('finish_over_frame'))
                    self.assertLessEqual(num('finish_over_frame'),num('ready'))
                    continue
                self.assertEqual(num('scheduled'),n*(131 if suffix=='positions' else 256))
                self.assertEqual(num('available'),num('paired')+num('gained'))
                self.assertEqual(num('lost')+num('paired'),int(records[sky,'oracle',p]['available']))
                self.assertEqual(num('scheduled'),num('available')+num('missing')+int(r.get('unsupported',0)))
                if suffix=='positions':
                    self.assertEqual(num('available'),num('correct')+num('wrong')+num('abstained'))
                else:
                    for k in ('minus25','plus25','minus40','plus40','false'):
                        self.assertLessEqual(num(k),num('available'))
                if sky=='all':
                    for k in ('available','paired','lost','gained','missing'):
                        self.assertEqual(num(k),sum(int(x[k]) for (s,mode,policy),x in records.items()
                                                    if mode==m and policy==p and s!='all'))
