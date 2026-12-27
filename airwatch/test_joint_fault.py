import unittest
from unittest.mock import patch

import numpy as np

from .age_exposures import fit
from .age_profile import inputs
from .age_sparse import recover
from .joint_fault_alignment import alignment,report
from .freshness_trials import draw
from .joint_fault_fit import CENTRE,GRID,costs,estimates,posterior
from .joint_fault_learn import correct,features,fit as train,LEARNED
from .joint_fault_results import score,summary
from .joint_fault_trials import SETS,SIZES,OFFSETS,design,rows
from .revision_trials import clips
from .test_age_profile import turn


def projected_turn():
    first,update,audit = turn(True)
    # Move the observer away from the exactly broadside sample at t=0.
    audit['eye'] = [-500.,0.,0.]
    audit['views'] = []
    for t,p,v in audit['fixes']:
        ray = p-audit['eye']
        ray /= np.linalg.norm(ray)
        u = v/np.linalg.norm(v)
        q = u-ray*(ray@u)
        strength = np.linalg.norm(q)
        audit['views'].append((t,q/strength,strength))
    return first,update,audit


class JointFaultTests(unittest.TestCase):
    def test_reinforcement_flips_on_recovery(self):
        x = dict(estimates=dict(raw=20.))
        event = dict(verified=True,early=False,results=[x,x])
        r = dict(size=20.,age_step_m=12.,arms={'1':event,'-1':None,'0':None})
        self.assertTrue(alignment(r)[0]['paired'])
        self.assertTrue(alignment(dict(r,age_step_m=-12.))[1]['paired'])
        with self.assertRaises(ValueError):
            alignment(dict(r,age_step_m=0.))
        with self.assertRaises(ValueError):
            list(report([dict(r,case='clean',offset=0.,seed=803004,channel='both')]))

    def test_pooled_error_and_gain_keep_shared_trials_together(self):
        start,count = 803004,24
        x = dict(estimates=dict(raw=32.,combined=25.),speed=40.,linked=False)
        event = dict(verified=True,early=False,results=[x,x])
        def examples():
            for seed in range(start,start+count):
                for case in ('clean','drift','jitter','loss'):
                    for channel in range(7):
                        yield dict(case=case,channel=str(channel),direction='none',seed=seed,
                                   size=25.,arms={'0':None,'1':event,'-1':None})
        x['curves'] = {m:np.zeros_like(GRID) for m in ('motion','camera','flexible','profile')}
        with patch.dict(SETS,test=('test',start,count)),patch(
                'airwatch.joint_fault_results.clips',return_value=['one']):
            out = list(summary(examples(),'test',('raw','combined'),pool=True))
            a = next(r for r in out if r['case']=='all' and r['method']=='combined')
            self.assertEqual((a['paired'],a['change_pp'],a['se_pp']),(24*28,50.,0.))
            self.assertEqual((a['delta_mae_m'],a['se_mae_m']),(-7.,0.))
            with self.assertRaises(ValueError):
                list(summary(list(examples())[1:],'test',('raw','combined'),pool=True))

    def test_translation_invariant_and_independent(self):
        x = dict(speed=42.,sigma=3.,n=8,velocity=.1,optical=.3,information=2.,joint=.2,
                 consensus=True,linked=True,disagreement=.2,estimates=dict(raw=25.),
                 curves={m:GRID*3 for m in ('motion','camera','flexible','profile')})
        other = dict(x,seed=10,offset=3.,channel='both',size=11.,signal=1.,
                     name='forbidden',verified=True,estimates=dict(raw=-12.))
        np.testing.assert_array_equal(features([x]),features([other]))
        e = dict(verified=True,early=False,results=[x,x])
        role,seed,_ = SETS['fit']
        r = dict(name=clips(role)[0],seed=seed,size=29.,arms={'1':e,'-1':None,'0':None})
        spec = train([r],0)
        a = correct([x],spec)
        b = correct([dict(x,speed=12.),other],spec)
        self.assertEqual(a.shape,(1,len(LEARNED)))
        np.testing.assert_allclose(a[0],b[1])
        np.testing.assert_allclose(a[0,:2],4.)
        with self.assertRaises(ValueError):
            train([dict(r,seed=SETS['tune'][1])],0)
        with self.assertRaises(ValueError):
            features([dict(x,velocity=np.nan)])

    def test_cluster_checks_and_silent_misses(self):
        _,start,count = SETS['test']
        def examples():
            for seed in reversed(range(start,start+count)):
                size,offset = design('test',seed,'')
                for name in clips('test'):
                    yield dict(name=name,seed=seed,case='clean',channel='fresh',direction='none',
                               size=size,offset=offset,arms={'0':None,'1':None,'-1':None})
        detailed = list(summary(examples(),'test',('raw',),True))
        total = list(summary(examples(),'test',('raw',)))
        self.assertEqual(len(detailed),24)
        self.assertEqual(total[0]['n'],2400)
        self.assertEqual(sum(r['controls'] for r in detailed),2400)
        self.assertTrue(all(r['se_pp']==0 and not r['eligible'] for r in detailed))
        with self.assertRaises(ValueError):
            list(summary(list(examples())[1:],'test'))

    def test_silent_control_and_sign(self):
        result = dict(estimates=dict(raw=25.,combined=25.),speed=45.,linked=True,
                      curves={m:np.zeros_like(GRID) for m in ('motion','camera','flexible','profile')})
        hit = dict(results=[result,result],early=False,verified=True)
        row = dict(arms={'0':None,'1':hit,'-1':hit},size=25.)
        def compare():
            return [v for m,v in score(row,0) if m=='flexible']
        ahead,behind = compare()
        self.assertTrue(ahead['paired'] and ahead['within5'])
        self.assertTrue(behind['wrong'] and not behind['paired'])
        row['arms']['0'] = hit
        ahead,behind = compare()
        self.assertTrue(ahead['false'] and ahead['within5'] and not ahead['paired'])
        self.assertFalse(behind['false'])

    def test_grid_matches_direct_cost(self):
        first,update,audit = projected_turn()
        t,k,v,_,anchor,_,_,_ = inputs(first,update,audit)
        rays = recover(audit['views'],v)
        self.assertIsNotNone(rays)
        knots = np.array([-2.,0.,2.])
        rss,vol = costs(t,k,v,anchor,0.,rays,knots)
        self.assertEqual((rss[CENTRE],vol[CENTRE]),(0.,0.))
        for i in (0,9,19,26,32):
            comparison = fit(t,k,v,anchor,GRID[i],0.,knots,rays)
            self.assertAlmostEqual(rss[i],comparison,places=6)
        self.assertLess(rss[26],rss[CENTRE])

    def test_zero_evidence_and_finite_prior(self):
        prob = posterior(np.zeros_like(GRID))
        self.assertAlmostEqual(prob[CENTRE],.5)
        self.assertAlmostEqual(prob@GRID,0.)
        self.assertAlmostEqual(prob.sum(),1.)
        with self.assertRaises(ValueError):
            posterior(GRID,1.)

    def test_observed_sign_and_prefix(self):
        first,update,audit = projected_turn()
        original,diagnostic,ok = estimates(first,update,audit)
        self.assertTrue(ok)
        self.assertGreater(diagnostic['motion']['lag_s'],0.)
        self.assertGreater(original['motion'],original['raw'])
        audit['fixes'].append(None)
        audit['views'].append(None)
        first.update(size=100.,offset=2.,seed=12,case='drift')
        self.assertEqual(estimates(first,update,audit)[0],original)

    def test_design_and_controls(self):
        start = SETS['test'][1]
        self.assertEqual({design('test',s,'unused') for s in range(start,start+12)},
                         {(size,lag) for size in SIZES for lag in OFFSETS})
        scene = draw('cross_40_750',start,None,None)
        out = list(rows(scene,'cross_40_750',start,'test'))
        self.assertEqual(len(out),28)
        for r in out:
            self.assertEqual(set(r['arms']),{'-1','0','1'})
            if r['channel'] in ('velocity','fresh'):
                self.assertEqual(r['age_step_m'],0.)
            else:
                self.assertGreater(r['age_step_m']*(1 if r['direction']=='recovery' else -1),0.)
