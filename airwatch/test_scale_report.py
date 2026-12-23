from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from flight import Fleet
from .phase_campaign import measure as phase
from .phase_report import summarize as summary
from .scale_campaign import measure,validate
from . import scale_report
from .scale_report import matched,summarize
from .check_archive import rows,verify_files
from .check_scale import reconcile


class ScaleReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        f = Fleet()
        old,arms = [],[]
        for seed in (0,1):
            spec = dict(actor='DA42',phase='crosswind',hz=5,condition='larger_noise',seed=seed)
            obs = phase(f,spec)
            orig = obs['rows']
            old.extend(dict(spec,**obs['reference'],**r,control=orig[0]) for r in orig)
            rows = measure(f,spec,obs)
            validate(spec,rows,obs)
            arms.extend(matched(spec,rows))
        cls.refs = [r for r in summary(old) if r['scope']=='all']
        cls.panels = list(summarize(arms))
        cls.arms = arms
        cls.spec,cls.obs,cls.rows = spec,obs,rows

    def test_exact_denominators(self):
        self.assertEqual(reconcile(self.refs,self.panels),80)
        for field in ('windows','scale_p50','quiet','shared_hits','original_gained','alerts'):
            bad = deepcopy(self.panels)
            noncontrol = next(r for r in bad if r['case']=='side25')
            noncontrol[field] = 1000
            with self.subTest(key=field),self.assertRaises(ValueError):
                reconcile(self.refs,bad)

    def test_publish_and_read_back(self):
        with TemporaryDirectory() as tmp,patch.object(scale_report,'collect',return_value=self.arms):
            root = Path(tmp)
            (root/'plan.json').write_text('{}',encoding='utf8')
            out = root/'tables'
            scale_report.publish(root,root,out)
            self.assertEqual(verify_files(out),1)
            self.assertEqual(reconcile(self.refs,rows(out/'summary.csv')),80)

    def test_no_preselection(self):
        bad = deepcopy(self.rows)
        bad[0]['early'] = not bad[0]['early']
        with self.assertRaises(ValueError):
            validate(self.spec,bad,self.obs)
        with self.assertRaises(ValueError):
            reconcile(self.refs,self.panels[:-1])
