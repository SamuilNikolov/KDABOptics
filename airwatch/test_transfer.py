import json
from pathlib import Path
import unittest

import numpy as np

from .epoch_demo import events,load as demo
from .freshness_trials import clips,draw
from .latency_bank import FEATURES,histories,simulate
from .transfer_data import TRAIN,CAL,TEST,EXTRA,held,amplitudes,rescale
from .transfer_eval import first,paired,evaluate
from .transfer_intervals import padding,mirror,pool
from .transfer_model import examples,inputs,predict,decisions,load
from .transfer_stream import DEFAULT,TransferStream
from .transfer_train import threshold


class TestTransfer(unittest.TestCase):
    def test_splits_are_disjoint(self):
        seen = set()
        for start,n in (TRAIN,CAL,TEST,*EXTRA.values()):
            seeds = set(range(start,start+n))
            self.assertFalse(seeds & seen)
            seen.update(seeds)
        self.assertEqual(sum(map(held,clips())),10)
        self.assertEqual({n.split('_')[-1] for n in clips() if not held(n)},{'C172P','B739','DA42'})
        self.assertEqual(amplitudes('challenge',1,'A'),(0,55,-55,65,-65))
        with self.assertRaises(ValueError):
            pool([dict(clip='case_A320neo')],False)

    def test_rescale_keeps_controls_and_delays_only_the_shift(self):
        name = 'cross_40_750'
        scene = draw(name,97,Path('.'),None)
        p,start,_,data,repeats = next(histories(scene,97,name))
        shifts = (0,15,-15,35,-35)
        shifted = rescale(scene,data,start+2,shifts)
        for i,(f,points) in shifted.items():
            self.assertEqual(f,data[i][0])
            self.assertEqual(points[0],data[i][1][0])
            distance = np.linalg.norm(np.subtract(points[25],points[0]))
            self.assertAlmostEqual(distance,15. if scene[7][i]>=start+2 else 0.)
        old = simulate(scene,start,data,repeats)
        new = simulate(scene,start+2,shifted,repeats)
        # Relative time and early labels change. No causal control field may change.
        self.assertEqual([r[2:] for r in old[0]],[r[2:] for r in new[0]])

    def test_motion_features_blind_to_image(self):
        a = np.ones((2,len(FEATURES)))
        a[1,13:19] = np.nan
        x = inputs(a,False)
        np.testing.assert_equal(x[0],x[1])
        self.assertFalse(np.array_equal(*inputs(a,True)))

    def test_candidate_labels_and_reflection(self):
        x = [1.]*len(FEATURES)
        a = [0.,0,'verified',0,x]
        b = [-1.,1,'absent',0,x]
        samples = examples([{'rows':{'0':[a],'25':[a,b],'-25':[a]}}])
        np.testing.assert_equal(samples.correct,[0,1,0,0])
        np.testing.assert_equal(samples.weight,[4.,.5,.5,1.])
        doubled = mirror(samples)
        np.testing.assert_equal(doubled.correction_s[4:],-samples.correction_s)
        self.assertEqual(doubled.observations[4,13],1)
        self.assertEqual(doubled.observations[4,14],-1)

    def test_threshold_includes_silent_controls(self):
        groups = np.repeat(['a','b'],100)
        idx = np.array([0,0,1,2,100,101])
        scores = np.array([4.,5.,2.,1.,3.,2.5])
        self.assertEqual(threshold(groups,idx,scores),2.5)
        self.assertEqual(threshold(groups,idx,scores,0.),5.)
        with self.assertRaises(ValueError):
            threshold(groups,idx,np.full(len(idx),-np.inf))

    def test_first_only_and_pair_disqualification(self):
        take = first(np.array([1,1,2,3]),np.array([False,True,True,True]),5)
        np.testing.assert_equal(take,[-1,1,2,3,-1])
        meta = (None,None,np.array([0,15,-15,35,-35]),np.zeros(5,dtype=int))
        batch = (np.ones(4),np.array([False,False,True,False]),np.array([True,True,True,False]),
                 np.array([10,14,-15,35]))
        table = evaluate(meta,batch,take,True,None)
        np.testing.assert_equal(table[:,3],[0,1,0,0,0])
        take[0] = 0
        self.assertFalse(evaluate(meta,batch,take,True,None)[:,3].any())

    def test_uncertainty_is_paired_by_history(self):
        miss = np.repeat(np.arange(19.),5)
        miss[::5] += 2.
        self.assertEqual(padding(miss),19.)
        with self.assertRaises(ValueError):
            padding(np.full(20,-np.inf))
        self.assertEqual(paired(np.array([1.,0.,0.,0.]),np.zeros(4),[0,0,1,1]),(25.,25.))


class TestPublicTransfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = load(DEFAULT)['continuous']

    def test_parameter_contract(self):
        data = json.loads(DEFAULT.read_text(encoding='utf8'))
        self.assertEqual(set(data),{'features','models'})
        self.assertEqual(set(data['models']),{'continuous'})
        m = data['models']['continuous']
        self.assertEqual(set(m),{'kind','image','center','scale','layers','pad_m','cut','camera_cut'})
        self.assertTrue(m['image'])
        self.assertGreaterEqual(m['pad_m'],0.)
        self.assertTrue(np.isfinite(m['scale']).all())

    def test_inference_is_sample_local(self):
        x = np.random.default_rng(8).normal(size=(15,len(FEATURES)))
        x[:,3] = 50.
        x[::2,13] = np.nan
        logits,interval = predict(x,self.model)
        self.assertTrue((np.diff(interval,axis=1)>=0).all())
        self.assertFalse(decisions(x,self.model)[1][::2].any())
        for i,row in enumerate(x):
            logit,bounds = predict([row],self.model)
            np.testing.assert_allclose(logits[i],logit[0],atol=1.e-4)
            np.testing.assert_allclose(interval[i],bounds[0],atol=1.e-4)
        with self.assertRaises(ValueError):
            predict(x[:,:-1],self.model)

    def test_stream_prefix_and_duplicate(self):
        tape = events(demo('diamond'),'combined')
        def run(source):
            stream = TransferStream('DEMO',self.model)
            out = list(stream.run(source))
            self.assertLessEqual(len(stream.monitor.ages),len(stream.pending)+13)
            return out
        all_rows = run(tape)
        self.assertTrue(all_rows)
        half = run(tape[:len(tape)//2])
        self.assertEqual(half,all_rows[:len(half)])
        index = next(i for i,e in enumerate(tape) if e['kind']=='report')
        self.assertEqual(run(tape[:index+1]+tape[index:]),all_rows)
        for row in all_rows:
            if row['transfer_response']:
                lo,hi = row['transfer_interval_m']
                self.assertTrue(lo<=row['transfer_estimate_m']<=hi)
                self.assertGreater(row['change']['image_component_m'],2.)

    def test_stream_matches_simulator_on_analytical_tracks(self):
        # A separate end-to-end path, including geographic conversion and repeated packets.
        from sitegeo import llh
        positive = 0
        name = 'cross_40_750'
        for seed in range(4):
            scene = draw(name,seed,Path('.'),None)
            for p,start,_,packets,repeats in histories(scene,seed,name):
                if p not in ('ordinary','hidden','recovery'):
                    continue
                rows = simulate(scene,start,packets,repeats)
                for s in (0,25,-50):
                    tape = [dict(kind='frame',arrival_s=t,data=f) for t,f in scene[5]]
                    for i,(fix,states) in packets.items():
                        lon,lat,h = llh(states[s]).tolist()
                        row = dict(id='A',lon=lon,lat=lat,h=h,t=float(scene[7][i]),
                                   position_t=fix.t,velocity_enu_mps=list(fix.speed))
                        tape.append(dict(kind='report',arrival_s=fix.arrival,data=row))
                        if repeats[i]:
                            tape.append(dict(kind='report',arrival_s=fix.arrival+.85,data=row))
                        tape.append(dict(kind='tick',arrival_s=fix.due))
                    tape.sort(key=lambda e:(e['arrival_s'],e['kind']=='tick'))
                    stream = TransferStream('A',self.model)
                    actual = [r['decision_s']-start for r in stream.run(e for e in tape if e['arrival_s']<=16.)
                              if r['transfer_response']]
                    expected = [t for t,_,_,_,x in rows[s] if decisions([x],self.model)[1][0]]
                    np.testing.assert_allclose(actual,expected,atol=.00001)
                    positive += len(expected)
        self.assertGreater(positive,0)
