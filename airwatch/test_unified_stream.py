import json
import unittest

from . import change_stream,track_stream
from .test_change_stream import changed
from .test_rate_stream import inputs
from .test_track_stream import flatten
from .unified_stream import ArrivalQueue,stream


class UnifiedTests(unittest.TestCase):
    def test_one_association_across_channels(self):
        events = changed()
        rows = list(stream(events,ArrivalQueue(),'A'))
        json.dumps(rows,allow_nan=False)
        old = list(track_stream.stream(events,ArrivalQueue(),'A'))
        alternative = list(change_stream.stream(events,ArrivalQueue(),'A'))
        for key in ('reports','velocity','height'):
            for a,b in zip(flatten(rows,key),flatten(old,key),strict=True):
                self.assertEqual({k:a[k] for k in b},b)
        for a,b in zip(flatten(rows,'reports'),flatten(alternative,'reports'),strict=True):
            self.assertEqual(a['changes'],{k:v for k,v in b.items() if k!='peak'})
        velocity = flatten(rows,'velocity')
        v = velocity[46]
        self.assertGreaterEqual(v['decision_s'],v['t']+.75)
        self.assertEqual([a['intervals'] for a in v['chords']],[5,10,20])
        for chord in v['chords']:
            self.assertAlmostEqual(chord['measures']['ray']['right_mps'],5.)
            self.assertEqual(chord['support']['samples'],chord['intervals']+1)
            self.assertNotIn('span',chord['measures'])

    def test_epoch_abandons_pending_and_missing_rate_resets_chord(self):
        events = changed()
        for e in events:
            if e['kind']=='frame':
                e['data']['epoch'] = int(e['data']['t']>=5.)
        rows = list(stream(events,ArrivalQueue(),'A'))
        unfinished = flatten(rows,'unfinished')
        self.assertTrue(unfinished)
        self.assertTrue(all(r['epoch']==0 and r['status']=='epoch_change' for r in unfinished))
        data = inputs()
        for e in data:
            if e['kind']=='report' and e['data']['t']==5.:
                del e['data']['velocity_enu_mps']
        v = flatten(list(stream(data,ArrivalQueue(),'A')),'velocity')
        self.assertTrue(v[24]['chords'])
        self.assertFalse(any(a['chords'] for a in v[25:31]))
        self.assertTrue(v[31]['chords'])

    def test_no_measurements_when_camera_missing(self):
        data = [a for a in inputs() if a['kind']=='report']
        rows = list(stream(data,ArrivalQueue(),'A'))
        for k in ('velocity','height','reports'):
            values = flatten(rows,k)
            self.assertEqual(len(values),50)
            self.assertTrue(all(a['status']=='no_exposure' for a in values))
