"""Tiny synthetic track audits for paired secondary type comparisons."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .recordings import MODELS
from .score import table
from .secondary_delta import compare,load


class SecondaryDeltaTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base,self.alt = (Path(temp.name)/k for k in ('base','alt'))
        self.tracks = [dict(clip=run+'/'+actor,actor=actor,n=12,secondary=0,secondary_calls=0,
                            secondary_correct=0)
                       for run in ('WX_Heavy_departure','WX_Heavy_landing','M4_roof','M6_roof')
                       for actor in MODELS]
        self.clip = self.tracks[0]['clip']

    def write(self,path,observations):
        path.mkdir(exist_ok=True)
        tracks = {r['clip']:r.copy() for r in self.tracks}
        rows = [dict(clip=self.clip,frame=1,reference='C172P',prediction='C172P',match='target',track=1)]
        for i,(clip,frame,ref,pred) in enumerate(observations):
            rows.append(dict(clip=clip,frame=frame,reference=ref,prediction=pred,match='secondary',
                             track=i+(10 if path==self.base else 50)))
            tracks[clip]['secondary'] += 1
            tracks[clip]['secondary_calls'] += bool(pred)
            tracks[clip]['secondary_correct'] += ref==pred
        table(path/'tracks.csv',list(tracks.values()))
        table(path/'associations.csv',rows)

    def test_shared_and_one_sided_localizations(self):
        c,a,b = self.clip,'DA42','DA62'
        self.write(self.base,[(c,1,a,a),(c,1,b,None),(c,2,a,a),(c,3,a,b),(c,4,b,b)])
        self.write(self.alt,[(c,1,b,b),(c,1,a,b),(c,3,a,a),(c,4,b,None),(c,5,a,a)])
        (wx,m4,m6),rows = compare(self.base,self.alt)
        self.assertEqual([r['union_localized'] for r in (wx,m4,m6)],[6,0,0])
        self.assertNotIn('miss_to_miss',wx)
        self.assertEqual(wx['both_localized'],4)
        for run in ('baseline','variant'):
            self.assertEqual(wx[run+'_localized'],5)
            self.assertEqual(wx[run+'_abstain'],1)
        for key in ('correct_to_wrong','wrong_to_correct','abstain_to_correct','correct_to_abstain',
                    'correct_to_miss','miss_to_correct','lost_localized','new_localized'):
            self.assertEqual(wx[key],1,key)
        self.assertEqual((wx['new_correct'],wx['lost_correct']),(3,3))
        self.assertEqual([(r['clip'],r['reference'],r['union_localized']) for r in rows],[(c,a,4),(c,b,2)])

    def test_reject_duplicate_keys_and_primary(self):
        row = (self.clip,2,'DA42','DA42')
        self.write(self.base,[row,row])
        with self.assertRaisesRegex(ValueError,'duplicate'):
            load(self.base)
        self.write(self.base,[(self.clip,2,'C172P',None)])
        with self.assertRaisesRegex(ValueError,'invalid secondary'):
            load(self.base)

    def test_require_matching_audits(self):
        self.write(self.base,[])
        self.tracks[0]['n'] += 1
        self.write(self.alt,[])
        with self.assertRaisesRegex(ValueError,'frame counts'):
            compare(self.base,self.alt)
        self.tracks[0]['secondary'] = 1
        self.write(self.alt,[])
        with self.assertRaisesRegex(ValueError,'disagree'):
            load(self.alt)

    def test_no_reserve(self):
        self.tracks[-1]['clip'] = 'WX_ReserveLight_landing/B739'
        self.write(self.base,[])
        with self.assertRaisesRegex(ValueError,'development'):
            load(self.base)


if __name__=='__main__':
    unittest.main()
