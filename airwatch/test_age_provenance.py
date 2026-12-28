import unittest

import numpy as np

from .age_provenance import Calibration,Tags,compare,decode,pack
from .age_provenance_trials import histories
from .clock_crosscheck import check
from .snapshot_timing import inventory
from .age_window import evaluate


class Provenance(unittest.TestCase):
    def setUp(self):
        self.cal={('box',2):Calibration('box',2,.05,.30)}
        self.tag=dict(sample='k',valid=True,source='position_epoch',clock='box',generation=2,epoch=0.)

    def read(self,**changes):
        return decode('k',0.,dict(self.tag,**changes),self.cal)

    def test_exact_zero_is_allowed(self):
        r=self.read()
        self.assertEqual((r.age,r.state),(0.,'measured'))
        self.assertEqual(self.read(epoch=.03).age,-.03)
        with self.assertRaises(ValueError):
            pack([r,r])

    def test_absence_is_not_zero(self):
        self.assertEqual(decode('k',0.,None,self.cal).state,'missing')
        for attr,reason in ((dict(valid=1),'invalid'),(dict(epoch=float('nan')),'invalid'),
                (dict(epoch=True),'invalid'),(dict(sample='wrong'),'unmatched'),
                (dict(generation=3),'uncalibrated'),(dict(source='arrival'),'wrong_source')):
            r=self.read(**attr)
            self.assertEqual(r.state,reason)
            self.assertEqual(pack([r]).group[0],0)
            self.assertTrue(np.isnan(pack([r]).age[0]))

    def test_new_generation_is_separate(self):
        self.cal['box',3]=Calibration('box',3,.05,.30)
        seq=[self.read(),decode('b',1.,dict(self.tag,generation=3,sample='b'),self.cal)]
        self.assertEqual(pack(seq).group.tolist(),[1,2])
        with self.assertRaises(ValueError):
            Calibration('box',-1,0.,0.)

    def test_snapshot_is_untrusted(self):
        rows=[dict(lat=1,lon=2,seen_pos=s) for s in (0.,False,None,.8,1.,-2.)]
        n=inventory(dict(now=1234,aircraft=rows+[dict(lat=110,lon=3)]))
        self.assertEqual(n,dict(rows=7,without_position=1,positions=6,zero=1,
            missing_or_invalid=3,positive_through_800ms=1,above_800ms=1))

    def test_window_never_counts_receipt_time_as_verified(self):
        rows=[dict(sample=str(t),snapshot=t,report_minus_camera_m=40.*(t>=10),
                   camera_speed_mps=70.,tag=dict(self.tag,sample=str(t),epoch=t))
              for t in (2.,3.,4.,10.,11.,12.)]
        data=dict(start=0.,max_age=.8,calibrations=[vars(self.cal['box',2])],observations=rows)
        r=evaluate(data)
        self.assertEqual(r['state'],'ahead')
        np.testing.assert_allclose(r['timing_bounds_m'],[33.,47.])
        rows[-1]['tag']['source']='arrival'
        self.assertEqual(evaluate(data),dict(state='missing',timing={'wrong_source':1,'measured':5}))
        data['calibrations']*=2
        with self.assertRaises(ValueError):
            evaluate(data)


class Windows(unittest.TestCase):
    def setUp(self):
        self.t=np.r_[2:7,10:15].astype(float)
        self.after=self.t>8.
        self.v=70.
        self.age=np.where(self.after,.55,.25)
        self.delta=(.20-self.age)*self.v
        self.g=np.ones(10,int)
        self.tags=Tags(self.age+.20,self.g,.05,.30)

    def test_clock_offset_cancels(self):
        for shift in (-40.,0.,40.):
            r=compare(self.delta+shift*self.after,self.v,self.t,True,self.tags)
            self.assertAlmostEqual(r.lower,shift-7.)
            self.assertAlmostEqual(r.upper,shift+7.)
        r=compare(self.delta,self.v,self.t,True,self.tags,mode='independent')
        self.assertTrue(r.classify()['unresolved'])

    def test_restart_and_unmatched(self):
        split=Tags(self.tags.age,self.g+self.after,.05,.30)
        a=compare(self.delta,self.v,self.t,True,split)
        b=compare(self.delta,self.v,self.t,True,split,mode='independent')
        self.assertEqual((a.lower,a.upper),(b.lower,b.upper))
        unknown=Tags(np.nan,0,0.,0.)
        r=compare(self.delta,self.v,self.t,True,unknown,mode='required')
        self.assertTrue(r.classify()['missing'])
        self.assertFalse(r.classify()['conflict'])

    def test_conflict_on_jointly_impossible_epoch(self):
        invalid=Tags(np.where(self.after,-.20,.99),self.g,.04,.3)
        self.assertTrue(compare(self.delta,self.v,self.t,True,invalid).classify()['conflict'])
        self.assertFalse(compare(self.delta,self.v,self.t,True,invalid,
                                 mode='independent').classify()['conflict'])
        self.assertTrue(compare(self.delta,self.v,self.t,True,
                                Tags(2.,1,.02,.03)).classify()['conflict'])

    def test_unknown_or_lost_readings_do_not_create_conflict(self):
        h=self.age.copy()
        h[0]=4.
        self.assertTrue(compare(self.delta,self.v,self.t,self.t>2.,Tags(h,self.g,0.,.01))
                        .classify()['inside'])
        self.assertTrue(compare(self.delta,self.v,self.t,True,Tags(h,np.where(self.t>2.,1,0),0.,.01))
                        .classify()['inside'])

    def test_bounds_contain_actual_median_with_two_clock_domains(self):
        rng=np.random.default_rng(374)
        size=(200,10)
        g=rng.integers(0,3,size)
        v=rng.uniform(8.,80.,size)
        age=rng.uniform(0.,.8,size)
        delta=rng.normal(0.,20.,size)
        j=rng.uniform(0.,.1,size)
        offsets=rng.uniform(-.30,.30,(len(g),3))
        readout=age+rng.uniform(-j,j)+np.take_along_axis(offsets,g,axis=1)
        tags=Tags(np.where(g>0,readout,np.nan),g,j,.30)
        shared=compare(delta,v,self.t,True,tags)
        separate=compare(delta,v,self.t,True,tags,mode='independent')
        lag=np.median((delta/v+age)[:,:5],axis=1)
        actual=np.median((delta+v*(age-lag[:,None]))[:,5:],axis=1)
        self.assertTrue((shared.lower<=actual+1.e-9).all())
        self.assertTrue((shared.upper>=actual-1.e-9).all())
        self.assertTrue((shared.lower>=separate.lower-1.e-9).all())
        self.assertTrue((shared.upper<=separate.upper+1.e-9).all())

    def test_order_and_tags(self):
        with self.assertRaises(ValueError):
            compare(self.delta,self.v,self.t[::-1],True,self.tags)
        with self.assertRaises(ValueError):
            compare(self.delta,self.v,self.t,True,Tags(0.,.1,.05,.30))
        with self.assertRaises(ValueError):
            compare(self.delta,self.v,self.t,True,Tags(np.nan,2,.05,.30))

    def test_marked_reset_has_same_numbers(self):
        h=histories(4)
        for marked,silent in [('reset','false_valid'),('restart','silent_restart')]:
            np.testing.assert_equal(h[marked][0],h[silent][0])
            np.testing.assert_equal(h[marked][2].age,h[silent][2].age)
            self.assertTrue((h[marked][1].group!=h[silent][1].group).any())

    def test_second_clock_without_common_samples(self):
        untested=check(self.t,self.after,self.tags,self.tags)
        self.assertFalse(untested.tested)
        result=compare(self.delta,self.v,self.t,True,self.tags)
        self.assertTrue(untested.apply(result,require=True).classify()['missing'])
        self.assertTrue(untested.apply(result,require=False).classify()['inside'])

    def test_disagreement_vetoes_only(self):
        other=Tags(self.age-.25+.4*self.after,self.g,.05,.30)
        mismatch=check(self.t,True,self.tags,other)
        self.assertTrue(mismatch.conflict)
        result=compare(self.delta,self.v,self.t,True,self.tags)
        self.assertTrue(mismatch.apply(result,require=True).classify()['conflict'])
        self.assertFalse(check(self.t,True,other,other).conflict)
        split=Tags(other.age,self.g+self.after,.05,.30)
        self.assertFalse(check(self.t,True,self.tags,split).tested)
