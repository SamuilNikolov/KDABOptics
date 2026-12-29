import csv
import unittest

import numpy as np

from .clock_conclusion import ROOT,SHAPE,SHIFT,paired,summarize,validate


class MatchedClock(unittest.TestCase):
    def test_published_rates_and_common_windows(self):
        with (ROOT/'flight_clock_final.csv').open(newline='') as f:
            raw=list(csv.DictReader(f,strict=True))
        with (ROOT/'flight_clock_matched.csv').open(newline='') as f:
            pairs=list(csv.DictReader(f,strict=True))
        self.assertEqual((len(raw),len(pairs)),(480,160))
        def key(r):
            return r['partition'],r['condition'],int(r['magnitude_m']),r['method']
        arms={(key(r),int(r['shift_m'])):r for r in raw}
        common={key(r):r for r in pairs}
        self.assertEqual((len(arms),len(common)),(480,160))
        for k,r in common.items():
            n=int(r['matched'])
            self.assertEqual(int(r['draws']),6069*int(r['views']))
            self.assertEqual(int(r['omissions']),int(r['passages']))
            prefix=common[(*k[:-1],'prefix')]
            self.assertEqual(n,int(prefix['matched']))
            self.assertEqual(int(r['both_hits']),int(prefix['both_hits'])+
                             int(r['both_added_vs_prefix'])-int(r['both_lost_vs_prefix']))
            self.assertLessEqual(int(r['both_hits']),min(int(r['minus_hits']),int(r['plus_hits'])))
            self.assertLessEqual(int(r['wrong_any_arm']),n)
            for shift,count in [(0,'control_alerts'),(k[2],'plus_hits'),(-k[2],'minus_hits')]:
                arm=arms[k,shift]
                scheduled=int(arm['trials'])
                used=int(arm['scored'])
                self.assertEqual(scheduled,int(r['draws']))
                self.assertTrue(n<=used<=scheduled)
                self.assertAlmostEqual(float(arm['coverage']),used/scheduled,delta=.00000051)
                rate=float(arm['signed_hit_rate'] if shift else arm['alert_rate'])
                hits=round(rate*used)
                self.assertTrue(0<=hits-int(r[count])<=used-n)
                if shift:
                    self.assertAlmostEqual(float(arm['signed_hits_per_trial']),hits/scheduled,delta=.00000051)

    def data(self):
        data=np.zeros(SHAPE)
        data[...,0:2]=1.
        data[...,8]=SHIFT
        # Third method absorbs the full event. First method has 25 m offset.
        data[...,2,8]=0.
        data[...,0,8]+=25.
        value=data[...,8]
        data[...,3]=abs(value-SHIFT)
        data[...,4]=data[...,3]**2
        data[...,5]=data[...,3]<=10.
        data[...,6]=abs(value)>=20.
        data[...,7]=(abs(value)>=20.)&(value*SHIFT>0.)
        return data

    def test_threshold_is_distinct_from_step_response(self):
        a=self.data()
        validate(a)
        records={r['method']:r for r in summarize(paired(a),1)
                 if r['partition']=='evaluation' and r['condition']=='fresh' and r['magnitude_m']==40}
        self.assertEqual(records['prefix']['both_hits'],10)
        self.assertEqual(records['raw']['control_alerts'],10)
        self.assertEqual(records['raw']['mean_response'],1.)
        self.assertEqual(records['raw']['both_hits'],0)
        self.assertEqual(records['whole']['mean_response'],0.)
        self.assertEqual(records['whole']['both_lost_vs_prefix'],10)
        self.assertEqual(records['whole']['omissions'],4)

    def test_all_arms_required(self):
        a=self.data()
        a[0,0,0,2,3,1:]=0.
        validate(a)
        self.assertTrue((paired(a)[0,0,0]==0.).all())
        a[0,0,0,2,3,8]=1.
        with self.assertRaises(ValueError):
            validate(a)

    def test_bad_derived_counters(self):
        for field in (0,1,2,3,4,5,6,7,8,9):
            a=self.data()
            a[1,2,2,1,0,field]+=3
            with self.assertRaises(ValueError):
                validate(a)
