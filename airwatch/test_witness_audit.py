import json
import unittest

from . import image_session
from .witness_audit import WitnessAudit,audit,demo


def packet(t):
    return dict(release=t+.5,api=t+.2,sample=t,point=[980.,2.,23.],velocity=[55.,0.,0.],
                time_source='position',witness=dict(sample=t-.05,arrival=t+.4,source='independent_state'))


class WitnessTests(unittest.TestCase):
    def test_demos_preserve_existing_decisions(self):
        original = image_session.audit(image_session.stream.demo(0.,'position','crossing'))
        for mode in ('equal','copied','jump','gaps'):
            report = audit(demo(mode))
            self.assertEqual(report['image_session'],original)
            stats = report['witness']
            self.assertEqual(sum(stats['reasons'].values()),11)
            if mode=='equal':
                self.assertEqual(stats['status'],'all_equal_check_source')
            if mode=='copied':
                self.assertEqual(stats['reasons']['not_independent'],11)
            if mode=='jump':
                self.assertEqual(stats['diagnostics']['jumps'],1)
                self.assertAlmostEqual(stats['absolute_step_s']['maximum'],.35)
            if mode=='gaps':
                self.assertEqual(stats['longest_run'],2)
                self.assertEqual(stats['reasons']['late'],3)
                self.assertEqual(stats['reasons']['missing'],2)

    def test_delivery_rules(self):
        events = [packet(i) for i in range(10)]
        events[0].pop('witness')
        events[1]['sample'] = None
        events[2]['sample'] = 2.25
        events[3]['time_source'] = 'api'
        events[4]['witness']['arrival'] = 4.51
        events[5]['witness']['sample'] = 5.45
        events[6]['witness']['source'] = 'receipt'
        w = audit(events)['witness']
        self.assertEqual(w['reasons'],dict(missing=1,declared_unusable=3,late=1,
                                          future=1,not_independent=1,comparable=3))
        self.assertEqual(w['diagnostics']['steps'],2)
        self.assertEqual(w['late_by_s']['n'],1)
        self.assertNotIn('980.',json.dumps(w))

    def test_gap_and_retreat(self):
        events = [packet(i) for i in (0,1,2,3,7,8,9)]
        events[1]['witness']['sample'] = -.05
        events[2]['witness']['sample'] = -.1
        stats = audit(events)['witness']
        flags = stats['diagnostics']
        self.assertEqual((flags['witness_repeated'],flags['witness_retreat'],flags['long_gap']),(1,1,1))
        self.assertEqual(flags['steps'],3)
        self.assertEqual(stats['longest_run'],3)

    def test_reject_bad_metadata(self):
        for key,value in [('arrival',True),('sample',float('nan')),('arrival',-1),
                          ('source','identity'),('extra',9)]:
            e = packet(1.)
            e['witness'][key] = value
            with self.assertRaises(ValueError):
                audit([e])
        with self.assertRaises(ValueError):
            audit([packet(1.),packet(0.)])

    def test_no_retroactive_timing(self):
        instance = WitnessAudit()
        instance.add(packet(1.))
        first = instance.summary()
        e = packet(2.)
        e['witness']['arrival'] = 3.
        instance.add(e)
        self.assertEqual(first['witness']['reasons']['late'],0)
        self.assertEqual(instance.summary()['witness']['reasons']['late'],1)
        self.assertEqual(instance.summary()['witness']['longest_run'],1)

    def test_legacy(self):
        events = list(image_session.stream.demo(-70.,'position','crossing'))
        result = audit(events)
        self.assertEqual(result['image_session'],image_session.audit(events))
        self.assertEqual(result['witness']['reasons']['missing'],11)
        self.assertIsNone(result['witness']['declared_minus_witness_s'])
