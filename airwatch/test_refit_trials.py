import unittest
import numpy as np

from .gap_evidence import Packet
from .refit_stream import History
from .refit_trials import design,first,score,prior,validate,INDEX,station,Fleet
from .test_onset_refit import examples


class RefitStudyTests(unittest.TestCase):
    def test_history_resets_and_reference_frame(self):
        t,u,p = examples()
        eye = np.array([321.,-281.,15.])
        def packet(i):
            o = dict(eye_enu=eye,track=7,ray_enu=u[0,i])
            return Packet(t[0,i],t[0,i],p[0,i]+eye,i,o,11)
        h = History()
        for i in range(17):
            self.assertIsNone(h.push(packet(i),False))
        a = h.push(packet(17),True)
        np.testing.assert_allclose(a['enu']['report_enu_m'],[25.,10.,-12.])
        np.testing.assert_allclose(a['optical']['optical_right_up_m'],[25.,-12.])
        for dt in (.15,.25):
            history = History()
            for j in range(18):
                shifted = Packet(dt*j,dt*j,p[0,j]+eye,j,packet(j).observation,11)
                result = history.push(shifted,j==17)
            self.assertEqual(result['status'],'measured')
        for broken in (Packet(3.8,3.8,None),Packet(3.6,3.6,p[0,-1],18,packet(17).observation,12),
                       Packet(4.,4.,p[0,-1],18,packet(17).observation,11)):
            h = History()
            for i in range(18):
                h.push(packet(i),False)
            self.assertLess(h.push(broken,True)['samples'],2)
            with self.assertRaises(ValueError):
                h.push(broken,True)

    def test_original_matches_full_study_and_no_future_leakage(self):
        spec = list(prior.tasks())[-1]
        _,data = prior.prepare(Fleet(),spec,design()['namespace'],'development')
        s = prior.profiles(data)['quick']
        d = prior.spatial(s,spec['sign'])
        x = prior.inputs(s,d,200)
        earlier = prior.assess(s,d,*prior.estimate(x))['robust45']
        a = first(x.stamps,x.rays,x.reports[INDEX])
        r = score(s,d[INDEX],a)
        self.assertFalse(r['early'])
        self.assertEqual(r['time'],[earlier['time'][i] for i in INDEX])
        self.assertEqual(r['original']['error'],[earlier['error'][i] for i in INDEX])
        i = np.where(a[0]>0)[0][0]
        end = a[0][i]+1
        b = first(x.stamps[:end],x.rays[:end],x.reports[INDEX[i]:INDEX[i]+1,:end])
        for name,fit in a[3].items():
            np.testing.assert_allclose(fit['value'][i],b[3][name]['value'][0],atol=1.e-8)

    def test_invalid_bound(self):
        spec = next(prior.tasks())
        r = station(Fleet(),spec,design())
        validate(spec,r)
        q = r['profiles']['nominal']['0']['linked']
        i = next(i for i,x in enumerate(q['error']) if x is not None)
        q['time_error'][i] = q['error'][i]+1.
        with self.assertRaises(ValueError):
            validate(spec,r)
