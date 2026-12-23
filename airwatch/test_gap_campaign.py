import unittest

from .gap_campaign import validate,validate_row
from .gap_evidence import aligned,scan
from .gap_replay import score,apply_loss,CASES
from .gap_report import aggregate
from .test_step_campaign import label_inputs


class GapCampaignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        clip,feed,state,delta = label_inputs()
        state[-1][25] = True
        stream = aligned(clip['optical'],apply_loss(feed,state[-1]),5)
        records = scan(stream,5)
        cls.rows = [dict(score(clip,state,delta,data),case=c,order=m,budget=g)
                    for c in CASES for (m,g),data in records.items()]
        cls.spec = dict(clip='example',hz=5,seed=2)
        strict = dict(eligible=False,peaks=0,pre=0,guarded_delay_s=None,guarded_aligned=False,
                      event_aligned=False,delivered=True)
        cls.refs = {(2,'example',5):{1:strict,2:strict}}
        cls.strict,cls.relaxed = cls.rows[0:2]

    def test_complete_and_matched(self):
        validate(self.spec,self.rows,self.refs)
        with self.assertRaisesRegex(ValueError,'missing'):
            validate(self.spec,self.rows[:-1],self.refs)
        changed = [dict(r,early=1) if r['case']=='side25' and r['budget']==1.5 else r for r in self.rows]
        with self.assertRaisesRegex(ValueError,'strict replay'):
            validate(self.spec,changed,self.refs)
        changed = [*self.rows[:-1],dict(self.rows[-1],opportunities=self.rows[-1]['opportunities']+1)]
        with self.assertRaisesRegex(ValueError,'unpaired packet'):
            validate(self.spec,changed,self.refs)

    def test_malformed_measurements(self):
        for change in (dict(bracket_end_s=-.01),dict(peak_gap_s=.6),dict(alert_s=0.),
                       dict(visual='broken_link'),dict(scaled_error=4.),dict(vector_error_m=10.),
                       dict(vertical_error_m=5.),dict(eligible=False),dict(guarded=2),dict(enu_m=[1.,2.])):
            with self.subTest(change=change),self.assertRaises(ValueError):
                validate_row(dict(self.relaxed,**change),5)

    def test_a_new_alarm_is_not_necessarily_a_new_success(self):
        prior = dict(alert_s=None)
        def paired(r,strict):
            return dict(r,clip='one',case='side25',baseline=prior,strict=strict)
        new = paired(self.relaxed,self.strict)
        lost = paired(dict(self.relaxed,aligned=False),self.relaxed)
        unverified = paired(dict(self.relaxed,correct_link=False),self.strict)
        summary = aggregate([new,lost,unverified,paired(self.strict,self.strict)])
        self.assertEqual(summary['windows'],4)
        self.assertEqual(summary['alarm'],3)
        self.assertEqual(summary['new_alarms'],2)
        self.assertEqual(summary['gained'],2)
        self.assertEqual(summary['lost'],1)
        self.assertEqual(summary['verified_gained'],1)
        self.assertEqual(summary['verified_lost'],1)
        self.assertEqual(summary['unverified_link'],1)
        self.assertEqual(summary['extra_aligned'],2)
        self.assertEqual(summary['extra_verified'],1)
        self.assertEqual(summary['bracket_s_p50'],.4)
        self.assertEqual(summary['vector_error_m_n'],2)
        self.assertEqual(summary['verified_plane_m_n'],1)

    def test_control_does_not_get_credited_for_alignment(self):
        row = dict(self.relaxed,clip='test',strict=self.strict,case='noisy')
        summary = aggregate([row])
        self.assertEqual(summary['alarm'],1)
        self.assertNotIn('aligned',summary)
        self.assertIsNone(summary['vector_error_m_p50'])
