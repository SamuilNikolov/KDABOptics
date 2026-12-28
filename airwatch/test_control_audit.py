import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from .control_audit import paths,identifier,digest


class AuditTests(unittest.TestCase):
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
