from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import joint_report as report,rate_report
from .check_archive import rows,verify_files
from .check_joint import POSITIONS,VELOCITIES,reconcile
from .test_rate_campaign import fixture


class JointReportTests(unittest.TestCase):
    def setUp(self):
        name = 'WX_Heavy_landing_DA42'
        self.clips = [name]
        base = [r for r in fixture() if r['case'] in VELOCITIES and r['window_s']==1.
                and r['threshold_mps']==2.]
        spec = dict(seed=0,clip=name)
        self.source = list(rate_report.summarize(rate_report.pair(dict(spec,noise=True),base)))
        crossed = []
        for p in POSITIONS:
            for r in base:
                item = dict(r,position=p)
                if p=='radial150' and r['case']=='nominal' and r['scale']=='reported':
                    item.update(first_s=2.,verified_s=2.,settled_s=2.)
                crossed.append(item)
        self.items = list(report.pair(spec,crossed))

    def test_position_response_can_disqualify_velocity(self):
        data = list(report.summarize(self.items))
        self.assertEqual(reconcile(data,self.source,self.clips,1),84)
        by_case = {r['case']:r for r in data if r['scope']=='all' and r['position']=='radial150'
                   and r['scale']=='reported'}
        control = by_case['nominal']
        hit = by_case['side5']
        self.assertEqual(control['confirmed_on_original_quiet'],1)
        self.assertEqual(control['gained'],1)
        self.assertEqual(hit['confirmed'],1)
        self.assertEqual(hit['paired'],0)
        self.assertEqual(hit['shared_quiet'],0)
        for k in ('gained','verified','shared_quiet','settled_votes','lost_support','error_delta_mps_n'):
            with self.subTest(k=k),self.assertRaises(ValueError):
                reconcile([dict(data[0],**{k:999})]+data[1:],self.source,self.clips,1)

    def test_archive(self):
        with TemporaryDirectory() as tmp,patch.object(report,'collect',return_value=self.items):
            root = Path(tmp)
            (root/'plan.json').write_text('{}',encoding='utf8')
            out = root/'out'
            report.publish(root,root,root,out)
            self.assertEqual(verify_files(out),1)
            self.assertEqual(reconcile(rows(out/'summary.csv'),self.source,self.clips,1),84)
            with self.assertRaises(FileExistsError):
                report.publish(root,root,root,out)
