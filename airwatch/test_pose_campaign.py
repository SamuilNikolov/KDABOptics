from copy import deepcopy
from itertools import product
import unittest

import numpy as np

from flight import Fleet
from sitegeo import llh
from .geometry import unit
from .pose_campaign import (AIRFRAMES,ARMS,PASSES,COATS,ANGLES,block,inventory,name,
                            schedule,validate)
from .pose_report import aggregate,contrast,paired,summarize
from .check_pose import reconcile


def fixture():
    fleet = Fleet()
    times = np.arange(480)/30.+382.
    states = fleet.at(times)['DA42']
    eye = np.array([1416.,413.,18.])
    optical = []
    for t,p in zip(times,states,strict=True):
        d = p[:3]-eye
        metric = dict(method='frontal_span',enu_m=p[:3].tolist(),range_m=float(np.linalg.norm(d)),
                      ellipsoid_m=float(llh(p[:3])[2]))
        o = dict(track=1,eye_enu=eye.tolist(),ray_enu=unit(d).tolist(),metric=metric,
                 attitude=dict(zip(ANGLES,p[3:6],strict=True)))
        optical.append(dict(t=t,observations=[o]))
    return fleet,dict(actor='DA42',phase='departure',optical=optical,
                      targets=[['DA42']]*len(times),eye=eye.tolist())


class PoseCampaignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = dict(seed=1,clip='example')
        cls.arm = dict(actor='DA42',phase='departure',width=1280,method='rank',coat='stock')
        cls.rows = list(block(*fixture(),1))

    def test_schedule(self):
        arms = {name(a,p,c,w)+'_'+m:dict(actor=a,phase=p,coat=c,width=w,method=m,clock='same')
                for a,p,c,(w,m) in product(AIRFRAMES,PASSES,COATS,ARMS)}
        plan = dict(experiment='native_inputs843',arms=arms,clips=dict.fromkeys(arms),repeats=12)
        inventory(plan)
        self.assertEqual(len(list(schedule(plan))),960)
        next(iter(arms.values()))['clock'] = 'other'
        with self.assertRaises(ValueError):
            inventory(plan)

    def test_measured_block_and_tampering(self):
        self.assertEqual(len(self.rows),80)
        validate(self.spec,self.rows)
        for attr,value in [('votes',46),('verified_mask',-1),('expected',1.),('alert_s',-1.),
                           ('early',not self.rows[0]['early']),('error',-1.)]:
            changed = deepcopy(self.rows)
            changed[0][attr] = value
            with self.subTest(attribute=attr),self.assertRaises(ValueError):
                validate(self.spec,changed)

    def test_control_must_be_usable_at_response(self):
        rows = list(paired(self.spec,self.arm,self.rows))
        index = next(i for i,r in enumerate(rows) if r['field']=='heading_deg' and
                     r['amount']==20 and r['threshold']==5. and r['method']=='level')
        hit = rows[index]
        self.assertTrue(hit['correct'])
        self.assertLess(hit['response'],0.)
        self.assertEqual(aggregate([hit])['correct_sign'],1)
        for field,value in [('early',True),('verified_mask',0),
                           ('verified_mask',self.rows[0]['verified_mask'] & ~(1<<hit['alert_index']))]:
            changes = deepcopy(self.rows)
            changes[0][field] = value
            r = list(paired(self.spec,self.arm,changes))[index]
            self.assertTrue(r['aligned'])
            self.assertFalse(r['paired'])

    def test_paired_panels(self):
        data = []
        for c,(w,m) in product(COATS,ARMS):
            arm = dict(self.arm,width=w,method=m,coat=c)
            data.extend(paired(self.spec,arm,self.rows))
        panels = list(contrast(data))
        self.assertEqual(len(panels),20*80)
        self.assertEqual(sum(r['windows'] for r in panels),36*80)
        self.assertFalse(any(r['a_only'] or r['b_only'] for r in panels))
        with self.assertRaises(ValueError):
            list(contrast(data[:-1]))

    def test_published_inventory(self):
        data = []
        for a,p,c,(w,m) in product(AIRFRAMES,PASSES,COATS,ARMS):
            arm = dict(actor=a,phase=p,coat=c,width=w,method=m)
            spec = dict(seed=1,clip=name(a,p,c,w)+'_'+m)
            data.extend(paired(spec,arm,self.rows))
        records,panels = list(summarize(data)),list(contrast(data))
        self.assertEqual(reconcile(records,panels,1),6400)
        with self.assertRaises(ValueError):
            reconcile(records,panels[:-1],1)
        panels[0]['a_only'] += 1
        with self.assertRaises(ValueError):
            reconcile(records,panels,1)
