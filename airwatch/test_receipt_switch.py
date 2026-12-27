import unittest
import json
from unittest.mock import patch,MagicMock

import numpy as np

from .freshness_trials import draw
from .position_stream import tape
from .receipt_switch_stream import replay,CALIBRATION
from .receipt_switch import cadence,delivered
from .receipt_mixture import combine
from .receipt_switch_policy import features,pick,RULES
from .receipt_switch_results import assess,load
from .receipt_switch_trials import CASES,COLUMNS,conditions,design,frozen,sample
from .revision_trials import sample as old_sample


class ReceiptSwitchTests(unittest.TestCase):
    def test_many_compact_counts_accumulate_without_wrapping(self):
        folder = MagicMock()
        folder.__truediv__.return_value.read_text.return_value = '{}'
        n = len(CASES)*3
        lengths = np.full(n,80,dtype='<u2')
        rows = np.zeros((int(lengths.sum()),len(COLUMNS)),dtype='<f4')
        with patch('airwatch.receipt_switch_results.plan',return_value={}),patch(
                'airwatch.receipt_switch_results.clips',return_value=['a']),patch(
                'airwatch.receipt_switch_results.decode',return_value=(rows,lengths)):
            x,counts,_,_,_ = load(folder,'dev')
            self.assertGreater(len(x),65535)
            self.assertEqual(sum(counts),len(x))

    def test_mixture_keeps_the_same_paired_blocks(self):
        normal = dict(n=np.array([8.,8.]),controls=np.array([4.,4.]),false=np.array([0.,1.]))
        shifted = dict(normal,false=np.array([4.,1.]))
        np.testing.assert_array_equal(combine(normal,shifted,.25)['false'],[1.,1.])
        with self.assertRaises(ValueError):
            combine(normal,dict(shifted,n=np.array([9.,9.])),.5)

    def test_stream_authority_and_prefix(self):
        spec = json.loads(CALIBRATION.read_text())
        data = list(tape('diamond','cancellation'))
        out = replay(data,'DEMO',spec)
        self.assertAlmostEqual(out['along_m'],25.69,places=2)
        self.assertGreaterEqual(out['emitted_s'],out['decision_s'])
        self.assertEqual(out,replay([e for e in data if e['arrival_s']<=out['emitted_s']],
                                    'DEMO',spec))
        self.assertIsNone(replay([e for e in data if e['kind']!='frame'],'DEMO',spec))
        self.assertIsNone(replay(data,'OTHER',spec))
        with self.assertRaises(ValueError):
            replay(data,'DEMO',dict(spec,model=dict(spec['model'],sd=[0.]*11)))
        with self.assertRaises(ValueError):
            replay([dict(kind='position_receipt',arrival_s=0.,data=dict(id='DEMO'))],'DEMO',spec)

    def test_prefix_and_clock_translation(self):
        t = .5*np.arange(16)
        t[8:] += .26
        history = [(x+.01,x) for x in t]
        x = cadence(t)
        self.assertGreater(x['joint'],10.)
        for k,v in cadence(t+121.023).items():
            self.assertAlmostEqual(v,x[k],places=9)
        self.assertEqual(delivered(history,3.9),cadence(t[:8]))
        self.assertEqual(delivered(history,9.),x)
        with self.assertRaises(ValueError):
            cadence([0.,1.,1.])

    def test_loss_is_indistinguishable_from_an_integer_period(self):
        t = .5*np.arange(16)
        t[8:] += .5
        missing = np.delete(.5*np.arange(17),8)
        self.assertEqual(cadence(missing),cadence(t))
        self.assertAlmostEqual(cadence(t)['joint'],0.)

    def test_inference_does_not_take_metadata(self):
        times = .5*np.arange(12)
        changed = times.copy()
        changed[7:] += .2
        x = np.array([list(cadence(t).values()) for t in (times,changed)])
        n = features(x).shape[1]
        spec = dict(cuts=dict.fromkeys(RULES,1.),
                    model=dict(mean=[0.]*n,sd=[1.]*n,intercept=0.,coef=[0.]*n))
        response = np.array([[-20.,0.,50.],[-18.,0.,51.]])
        out = pick(x,response,spec)
        self.assertEqual(out['joint_both'].tolist(),[-20.,0.])
        self.assertEqual(out['joint_blend'].tolist(),[-20.,51.])
        self.assertEqual(out['learned_both'].tolist(),[-20.,-18.])
        with self.assertRaises(ValueError):
            pick(np.zeros((2,len(COLUMNS))),response,spec)

    def test_first_response_scoring(self):
        x = np.zeros((5,len(COLUMNS)))
        x[:,1] = 1
        x[0,0] = 1
        x[:,2] = [1,2,3,4,7]
        lengths = np.array([0,2,1,1,1,0])
        values = np.array([25.,26.,-23.,20.,25.])
        truth = np.tile([0.,25.,-25.],(2,1))
        result = assess(x,lengths,values,truth)
        self.assertEqual(result['false'].tolist(),[False,True])
        self.assertEqual(result['early'].tolist(),[1,0])
        self.assertEqual(result['within5'].tolist(),[1,0])
        values[0] = values[3] = 0.
        result = assess(x,lengths,values,truth)
        self.assertEqual(result['within5'].tolist(),[2,1])
        self.assertEqual(result['by6'].tolist(),[2,0])

    def test_replay_and_pairing(self):
        seed = 810000
        name = 'cross_40_750'
        scene = draw(name,seed,None,None)
        rows = list(conditions(scene,name,seed))
        self.assertEqual(tuple(r[0] for r in rows),CASES)
        self.assertEqual(rows[0][-1],rows[1][-1])
        self.assertEqual(rows[0][-1],rows[-2][-1])
        self.assertNotEqual(rows[0][-1],rows[2][-1])
        case,switch,data,selected,truth,tags = rows[0]
        self.assertEqual(len(set(design('dev',seed+i) for i in range(12))),12)
        out = sample(scene,data,selected,truth,tags,switch,40.,frozen())
        ref = old_sample(scene,data,selected,truth,switch,40.,case,seed,name)
        for arm,k in zip(out,('0','1','-1'),strict=True):
            legacy = arm[arm[:,3]!=0.]
            self.assertEqual(bool(len(legacy)),bool(ref[k]))
            if len(legacy):
                self.assertAlmostEqual(float(legacy[0,3]),ref[k]['first']['estimate'],places=4)
                self.assertAlmostEqual(float(legacy[0,2]),ref[k]['delay'],places=4)
