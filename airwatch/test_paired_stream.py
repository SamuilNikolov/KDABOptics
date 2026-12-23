import json
import unittest

from .paired_stream import stream


def event():
    a = dict(camera='A',t=20.,clock_s=0.,eye_enu=[0.,0.,0.],ray_enu=[0.,1.,0.],angle_deg=.02,radius_m=.1)
    b = dict(a,camera='B',eye_enu=[25.,0.,0.],ray_enu=[-.01249902355,.999921884,0.])
    return dict(t=20.,track='one',observations=[a,b],report=dict(position_enu=[0.,2150.,0.],radius_m=9.))


class StreamTests(unittest.TestCase):
    def test_report_independence_and_optional_report(self):
        e = event()
        out = next(stream([e],70.,.05))
        self.assertEqual(out['difference']['components']['forward']['sign'],1)
        del e['report']
        optical = next(stream([e],70.,.05))
        self.assertEqual(optical['location'],out['location'])
        self.assertNotIn('difference',optical)
        json.dumps(optical,allow_nan=False)

    def test_timing_and_age(self):
        e = event()
        b = e['observations'][1]
        b['clock_s'] = .02
        out = next(stream([e],70.,.05))
        self.assertEqual(out['difference']['components']['forward']['sign'],0)
        b['t'] -= .04
        stale = next(stream([e],70.,.05))
        self.assertEqual(stale['location']['status'],'stale')
        self.assertNotIn('difference',stale)
        b['camera'] = 'A'
        with self.assertRaises(ValueError):
            next(stream([e],70.,.05))
