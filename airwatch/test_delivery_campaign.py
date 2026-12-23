import unittest

from .delivery_campaign import CASES,HOLDS,inputs,schedule,validate
from .delivery_report import aggregate


def row(case,hold):
    return dict(case=case,hold_ms=hold,measurement_s=None,alert_s=None,
                raw_s=None,raw_in_time=False,unsupported=False,
                usable=18,pre_alarm=0,history_only=0,wrong_link=0,unknown_link=0,
                gaps=0,late_alarms=0,reports_released=80,frames_released=480,
                frame_late=0,report_late=0,frame_reordered=0,report_reordered=0)


class DeliveryCampaignTests(unittest.TestCase):
    def test_independent_visual_frames(self):
        f = {'t':2.,'observations':[dict(track=5,rate={'speed_mps':10.})]}
        frames,labels = inputs(dict(optical=[f],targets=[['A320neo']]))
        self.assertEqual(frames,[{'t':2.,'observations':[dict(track=5)]}])
        self.assertEqual(labels,{2.:{5:'A320neo'}})
        self.assertIn('rate',f['observations'][0])
        with self.assertRaisesRegex(ValueError,'duplicate'):
            inputs(dict(optical=[f,f],targets=[['A320neo'],['A320neo']]))

    def test_matched_transport_and_consumer_time(self):
        spec = dict(profile='bursty')
        records = [row(k,h) for k in CASES for h in HOLDS]
        obj = dict(rows=records,frames=480,reports=80)
        validate(spec,obj)
        for change in (dict(frames_released=479,frame_late=1),dict(pre_alarm=1),
                       dict(alert_s=2.49,measurement_s=2.),dict(measurement_s=8.99,late_alarms=0)):
            changed = dict(obj,rows=records[:-1]+[dict(records[-1],**change)])
            with self.assertRaises(ValueError):
                validate(spec,changed)
        records[-1].update(measurement_s=8.3,raw_s=8.3,late_alarms=1)
        validate(spec,obj)
        records[-1].update(measurement_s=2.,raw_s=2.,raw_in_time=True,alert_s=2.806)
        validate(spec,obj)

    def test_paired_population_does_not_hide_dropped_windows(self):
        a = dict(row('side25',500),clip='x',standard_s=1.25,control_alarm=False,
                 raw_s=1.,raw_in_time=True,measurement_s=1.,alert_s=1.5)
        b = dict(a,standard_s=None,control_alarm=True)
        c = dict(a,measurement_s=8.75,raw_s=8.75,raw_in_time=False,alert_s=None,late_alarms=1)
        d = dict(a,standard_s=None,measurement_s=None,raw_s=None,raw_in_time=False,alert_s=None,usable=0)
        result = aggregate([a,b,c,d])
        self.assertEqual(result['windows'],4)
        self.assertEqual(result['measured'],3)
        self.assertEqual(result['delivered'],2)
        for k in ('clips','no_evidence','censored','delivered_quiet','vs250_both','vs250_gained','vs250_lost'):
            self.assertEqual(result[k],1)
        self.assertEqual(result['vs250_gain_s_p50'],-.25)
        self.assertEqual(result['wait_s_p50'],.5)

    def test_condition_schedule(self):
        tasks = list(schedule(dict(repeats=6,clips=list(range(24)))))
        self.assertEqual(len(tasks),432)
        self.assertEqual(len({tuple(t.values()) for t in tasks}),432)
