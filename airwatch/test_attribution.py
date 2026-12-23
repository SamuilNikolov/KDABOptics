import unittest

from sitegeo import llh
from .integrity import Feed,stream
from .test_integrity import observation


def source(n,kind='clean'):
    feed = Feed()
    frames = []
    for i in range(n):
        t = i/5
        items = []
        for j,key in enumerate(('A','B')):
            x = (-8.,8.)[j]
            o = observation(j,x)
            o['visual_model'] = ('DA42','C172P')[j]
            items.append(o)
            if i>=8 and kind=='silence':
                continue
            if i>=8 and key=='A' and kind=='no_fix':
                feed.add(dict(id=key,t=t,position_valid=False))
                continue
            flip = kind=='swap' and i>=8
            lon,lat,h = llh([-x if flip else x,1000.,0.])
            feed.add(dict(id=key,t=t,lon=float(lon),lat=float(lat),h=float(h),
                          model='DA62' if kind=='type' else o['visual_model']))
        frames.append(dict(t=t,observations=items))
    return frames,feed


class AttributionTests(unittest.TestCase):
    def test_no_attribution_without_prior(self):
        out = list(stream(*source(12),cohort=['A','B']))[-1]
        self.assertEqual(out['integrity'][0]['report_id'],'A')
        self.assertIsNone(out['integrity'][0]['attributed_id'])
        self.assertLess(out['cohort_check']['best_worst_m'],.001)

    def test_trusted_then_swapped(self):
        out = list(stream(*source(16,'swap'),cohort=['A','B'],trusted_until=1.4))
        self.assertEqual(out[7]['integrity'][0]['attributed_id'],'A')
        self.assertEqual(out[11]['scene_check']['status'],'identity_conflict')
        self.assertEqual(out[11]['cohort_check']['status'],'set_compatible')
        self.assertTrue(all(r['attributed_id'] is None for f in out[8:] for r in f['integrity']))

    def test_contradictory_type(self):
        out = list(stream(*source(12,'type'),trusted_until=1.4))[-1]
        self.assertEqual(out['integrity'][0]['type_evidence'],'conflict')
        self.assertIsNone(out['integrity'][0]['attributed_id'])

    def test_position_unavailable_and_silence(self):
        for kind,health,status in [('no_fix','position_unavailable','partial_unavailable'),
                                   ('silence','silent','all_unavailable')]:
            out = list(stream(*source(15,kind),cohort=['A','B'],trusted_until=1.4))
            self.assertEqual(out[-1]['report_health']['A'],health)
            self.assertEqual(out[-1]['cohort_check']['status'],status)
            self.assertEqual(out[-1]['integrity'][0]['status'],'report_gap')
            self.assertIsNone(out[-1]['integrity'][0]['attributed_id'])

    def test_invalid_packet_does_not_reactivate_stale_location(self):
        feed = Feed()
        feed.add(dict(id='A',t=1.,lat=29.,lon=-81.,h=0.))
        feed.add(dict(id='A',t=1.01,position_valid=False,lat=29.,lon=-81.,h=0.))
        self.assertFalse(feed.snapshot(1.02))
        self.assertEqual(feed.health(.8,['A'])['A'],'not_seen')
        with self.assertRaises(ValueError):
            feed.add(dict(id='A',t=1.02,position_valid=1))
        with self.assertRaises(ValueError):
            feed.add(dict(id='A',t=.9,position_valid=False))
