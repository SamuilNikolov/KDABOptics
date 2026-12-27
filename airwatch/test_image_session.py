import json
import unittest

from . import image_session as session
from .test_image_sparse import fixture


def report(t=1.,sample=1.,source='position'):
    return dict(release=t+.5,api=t,sample=sample,point=[0.,1000.,0.],
                velocity=[40.,0.,0.],time_source=source)


def frame(t=1.,objects=None):
    return dict(arrival=t+.05,t=t,objects=[[0.,1.,0.,10]] if objects is None else objects)


class SessionTests(unittest.TestCase):
    def test_missing_inputs(self):
        for events,status in [([], 'no_reports'),([report(sample=None)],'no_position_times'),
                              ([report(source='api')],'no_position_times'),
                              ([report()],'no_frame_in_time'),
                              ([frame(objects=[]),report()],'no_usable_bearing'),
                              ([frame(),report()],'no_linked_pair')]:
            result = session.audit(events)
            self.assertEqual(result['status'],status)
            json.dumps(result,allow_nan=False)

    def test_exclusion_and_clock_counts(self):
        events = [report(1.,None),report(2.,1.,'receipt'),report(3.,4.),
                  report(4.,4.1),report(5.,4.1),report(6.,3.)]
        result = session.audit(events)
        counts = result['counts']
        self.assertEqual(result['reports'],6)
        for k in ('duplicate','retreat','missing','untrusted','future','after_api'):
            self.assertEqual(counts[k],1)
        self.assertEqual(counts['accepted'],3)
        self.assertEqual(result['timing_s']['api_gap']['median'],1.)
        self.assertEqual(result['timing_s']['release_minus_sample']['maximum'],3.5)
        self.assertEqual(result['sources']['receipt'],1)

    def test_frozen_late_frame(self):
        late = frame()
        late['arrival'] = 1.6
        result = session.audit([report(),late,frame(2.),report(2.,2.)])
        self.assertEqual(result['counts']['delivered_frame'],1)
        self.assertEqual(result['counts']['linked_pair'],0)

    def test_effect_of_calibration(self):
        result = session.audit(session.stream.demo(-70.,'position','crossing'))
        self.assertEqual(result['status'],'candidate_for_review')
        self.assertEqual(result['counts']['retreat'],1)
        self.assertEqual(result['counts']['linked_pair'],10)
        self.assertEqual(result['counts']['same_sign'],1)
        self.assertEqual(result['timing_s']['frame_delay']['median'],.04)
        self.assertEqual(result['timing_s']['release_minus_sample']['maximum'],3.4)
        self.assertAlmostEqual(result['candidates']['source']['displacement_m'],-70.)
        self.assertIsNone(result['candidates']['direction'])
        self.assertNotIn('track',json.dumps(result))

    def test_reset(self):
        reader = session.Audit()
        reader.frame(**frame())
        reader.report(**report())
        reader.reset()
        self.assertEqual(reader.summary(),session.audit([]))

    def test_reject_bad_input(self):
        with self.assertRaises(TypeError):
            session.audit([dict(report(),truth=10)])
        for bad in (report(sample=float('inf')),report(sample=True),report(source='aircraft')):
            with self.assertRaises(ValueError):
                session.audit([bad])
        with self.assertRaises(ValueError):
            session.audit([report(),report()])

    def test_verify_every_rule(self):
        result = session.verify(fixture(),'mixed')
        self.assertEqual(result['histories'],3)
        self.assertEqual(result['methods'],4)
        self.assertEqual(sum(result['status'].values()),3)
