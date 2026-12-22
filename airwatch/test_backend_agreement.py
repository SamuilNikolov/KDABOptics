"""Synthetic checks for detector agreement under common and different delivery histories."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import numpy as np

from .backend_agreement import counts,events,evidence,report
from .backend_probe import compare


KEY = ('DA42','landing','blue','steady')


def sample(i,status='processed',label='DA42',late=False,angle=.02):
    r = dict(frame=i,scene_s=i/30,status=status,prediction='')
    if status!='processed':
        return dict(r,decision='dropped')
    return dict(r,prediction=label,late=late,angle_deg=angle,track=1,
                decision=('correct' if label=='DA42' else 'wrong' if label else 'abstained'))


class BackendAgreementTests(unittest.TestCase):
    def test_probe_conversion_and_gate(self):
        a = np.zeros((2,15),dtype=np.float32)
        b = a.copy()
        b[0,0] = 6.
        b[0,6:8] = [3.,4.]
        b[1,8] = 2.
        b[1,14] = 1.
        widths = np.array([64,96])
        stats = compare(a,b,widths)
        self.assertEqual(stats['n'],2)
        self.assertEqual(stats['gate_changes'],1)
        self.assertEqual(stats['max_center_px'],40.)
        self.assertEqual(stats['max_anchor_px'],32.)
        self.assertEqual(stats['max_orientation_deg'],7.)
        self.assertEqual(compare(a,a,widths)['changed_rows'],0)
        b[1,12] = np.nan
        with self.assertRaises(ValueError):
            compare(a,b,widths)

    def test_delivery_and_deadline(self):
        left = {KEY:[sample(i) for i in range(6)]}
        right = {KEY:[sample(0,late=True),sample(1,label=''),sample(2,label='DA62',angle=.04),
                      sample(3,'stale'),sample(4,label=''),sample(5)]}
        stats = counts(list(events(left,right)))
        self.assertEqual(stats['common'],5)
        self.assertEqual(stats['input_changes'],1)
        self.assertEqual(stats['matched_history'],3)
        self.assertEqual(stats['lost'],1)
        self.assertEqual(stats['switch'],1)
        self.assertEqual(stats['on_time_losses'],5)
        self.assertEqual(stats['deadline_only_losses'],1)
        self.assertEqual(stats['changed_after_input_difference'],1)
        self.assertEqual(stats['error_delta_deg_max'],.02)
        self.assertEqual(stats['both_answered'],2)

    def test_clock_loss_and_configuration(self):
        left = {KEY:[sample(0)]}
        params = dict(name='one',backend='cpu',hashes={'mask':'first'},edge=1920,threads=1)
        other = dict(params,name='two',backend='opencv',sustain=False)
        stats,diff = report((params,left),(other,left))
        self.assertEqual(diff,[])
        self.assertEqual(stats[0]['matched_history'],1)
        for change in ({'sustain':True},{'edge':1280},{'hashes':{}},{'backend':'cpu'},{'motion_scale':.64}):
            with self.assertRaises(ValueError):
                report((params,left),(dict(other,**change),left))
        for case in (sample(1),sample(0,'injected')):
            with self.assertRaises(ValueError):
                list(events(left,{KEY:[case]}))
        both = {KEY:[sample(0,'injected')]}
        self.assertIsNone(counts(list(events(both,both)))['error_delta_deg95'])

    @patch('airwatch.backend_agreement.rows')
    def test_auxiliary_matches_entire_trajectory(self,read):
        saved = {KEY:[sample(0),sample(1)]}
        original = deepcopy(saved)
        source = [dict(actor='DA42',phase='landing',coat='blue',frame=str(i),tick=str(i/30),
                       track='1',prediction='DA42',outcome='correct',candidate='DA42',margin='.21',
                       retained='False',reason='') for i in range(2)]
        read.return_value = source
        self.assertEqual(evidence(None,saved)[KEY,1]['direct_margin'],'.21')
        self.assertEqual(saved,original)
        for items in (source[:1],source+[source[1]],[source[0],dict(source[1],track='7')]):
            read.return_value = items
            with self.assertRaises(ValueError):
                evidence(None,saved)
