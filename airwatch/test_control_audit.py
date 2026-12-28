import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .control_audit import paths,identifier,digest


class AuditTests(unittest.TestCase):
    def test_release(self):
        from .check_camera_controls import check
        self.assertEqual(check(),234)

    def test_change_distinguishes_correction_silence_and_lost_position(self):
        from collections import Counter
        from .camera_effects import optical
        a=dict(status='supported',vote='DA62',aircraft='DA42',a_vote=None,b_vote='DA62')
        c=Counter()
        for b in (dict(a,vote='DA42',b_vote='DA42'),dict(a,vote=None,b_vote=None),dict(a,status='missing')):
            optical(c,a,b)
        self.assertEqual((c['swap_lost'],c['swap_to_right'],c['swap_to_silent'],c['position_lost']),(3,1,1,1))
        self.assertEqual((c['both'],c['vote_changed'],c['a_vote_changed']),(2,2,0))

    def test_changes_exclude_dropped_packets(self):
        from collections import Counter
        from .camera_effects import radio
        original=dict(control='missing',minus40='missing',plus40='missing')
        new=dict(control='inside',minus40='behind',plus40='unresolved')
        c=Counter()
        radio(c,original,new)
        self.assertEqual((c['usable_gained'],c['minus40_gained'],c['plus40_gained']),(1,1,0))

    def test_shared_intersection(self):
        from .control_report import align,MODES
        groups={m:{1:dict(status='supported'),2:dict(status='supported')} for m in MODES}
        groups['registered'][1]['status']='missing'
        self.assertEqual(align(groups),{2})
        del groups['trim'][1]
        with self.assertRaises(ValueError):
            align(groups)

    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.ref='hash','original','view','sky'
        self.meta=dict(shot='view',sky='sky',edge=1280,profile='Guarded 811')
        self.archived=self.root/'reference.json'
        self.archive={('original','hash'):self.archived}
        self.write(self.archived,'registered')
        original=digest(self.archived)
        self.plan=dict(plan=[['view','sky','trim'],['view','sky','fixed']],
                       archived=[[['original','hash'],original]])
        for i,mode in [(1,'trim'),(2,'fixed')]:
            folder=self.root/f'job{i:03}'
            folder.mkdir()
            path=folder/'motion.json'
            self.write(path,mode)
            header=dict(job=i,plan=identifier(self.plan),cohort='original',archived=original,
                        source='hash',first_eye_differences=0,trace=digest(path))
            (folder/'complete.json').write_text(json.dumps(header))

    def write(self,path,mode):
        frame=dict(slot=0,available=True,views=[[],[]])
        path.write_text(json.dumps(dict(summary=dict(self.meta,mode=mode),cameras={},samples=[frame])))

    def load(self):
        return list(paths(self.root,self.ref,self.archive,self.plan,1))

    def test_match_trace_to_intervention(self):
        self.assertEqual([r[0] for r in self.load()],['registered','trim','fixed'])
        self.write(self.root/'job002'/'motion.json','trim')
        with self.assertRaises(ValueError):
            self.load()

    def test_reject_modified_drift_count(self):
        path=self.root/'job001'/'complete.json'
        header=json.loads(path.read_text())
        header['first_eye_differences']=2
        path.write_text(json.dumps(header))
        with self.assertRaises(ValueError):
            self.load()

    def test_missing_or_repeated_arm(self):
        self.plan['plan'][0][-1]='fixed'
        with self.assertRaises(ValueError):
            self.load()
