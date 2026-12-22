"""Check paired exposures, abstentions and family votes before reading references."""
import unittest

from .family_vote import HEADS,combine,decisions,summarize


def batch(*labels):
    return {k:dict(clip='run',frame='2',found='True',other_tracks='0',angle='.01',anchor_px='1.',
                   visual_identified=str(bool(v)),candidate=v,prediction=v)
            for k,v in zip(HEADS,labels,strict=True)}


class FamilyVoteTests(unittest.TestCase):
    def test_mask_choice_can_change_vote(self):
        data = batch('DA42','DA62','DA42','DA62')
        calls = combine(data)
        self.assertEqual(calls['shared_majority'],'DA42')
        self.assertEqual(calls['mixed_majority'],'DA62')
        self.assertIsNone(calls['pair_any_unopposed'])
        for row in data.values():
            row.update(clip='different',correct='True',reference='B739',angle='0.')
        self.assertEqual(calls,decisions(data))

    def test_preserve_abstentions_and_missed(self):
        inputs = batch('DA42','','','')
        inputs['Standard']['candidate'] = 'DA62'
        result = combine(inputs)
        self.assertEqual(result['pair_any_unopposed'],'DA42')
        self.assertIsNone(result['pair_all_leaders'])
        self.assertIsNone(result['shared_majority'])
        self.assertIsNone(combine({k:dict(r,found='False',angle='',anchor_px='',candidate='',
                                          visual_identified='',prediction='') for k,r in inputs.items()}))

    def test_bad_measurements_and_unpaired_rejected(self):
        for change in (dict(frame='3'),dict(angle='.02'),dict(found='False'),dict(candidate='DA62'),
                       dict(other_tracks='2'),dict(visual_identified='False')):
            inputs = batch(*['DA42']*4)
            inputs['Twin'].update(change)
            with self.assertRaises(ValueError):
                combine(inputs)
        with self.assertRaises(ValueError):
            combine({k:dict(v,angle='nan') for k,v in inputs.items()})

    def test_streak_breaks_at_absent_frame_or_detection(self):
        w = combine(batch('DA42','DA62','DA42','DA62'))
        x = combine(batch('DA62','DA42','DA42','DA42'))
        rows = [(0,w),(1,w),(3,w),(4,None),(5,w),(6,x)]
        report = {r['policy']:r for r in summarize('DA62',rows)}
        self.assertEqual(report['Balanced']['longest_wrong_frames'],2)
        self.assertEqual(report['Balanced']['twin_confusions'],4)
        self.assertEqual((report['Balanced']['wrong_start'],report['Balanced']['wrong_end']),(0,1))
        self.assertIsNone(report['pair_unanimous']['wrong_start'])
        r = report['mixed_majority']
        self.assertEqual((r['gained_correct'],r['lost_correct'],r['new_wrong'],r['removed_wrong']),(4,1,1,4))
        self.assertEqual(r['missed'],1)
        self.assertEqual(report['pair_unanimous']['abstained'],5)
