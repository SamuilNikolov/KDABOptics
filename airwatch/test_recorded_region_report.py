from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import recorded_region_report as report
from .check_archive import rows,verify_files
from .check_recorded_region import reconcile
from .test_recorded_region import CASES,METHODS,fixture,replay


class RegionArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        clip,state = fixture()
        cls.clips = ['WX_Heavy_departure_DA42','WX_ReserveSquall_landing_DA62']
        cls.data = []
        for seed in (0,1):
            if seed:
                clip['targets'][360] = [None]
            results = [replay(clip,state,c,m) for c in CASES for m in METHODS]
            for name in cls.clips:
                cls.data.extend(report.pair(dict(clip=name,seed=seed),results))

    def test_missing_support_is_not_complete(self):
        panels = list(report.summarize(self.data))
        self.assertEqual(reconcile(panels,self.clips,2),160)
        r = next(row for row in panels if row['scope']=='all' and row['case']=='side25'
                 and row['method']=='nominal')
        self.assertEqual((r['windows'],r['eligible'],r['fully_covered'],r['available_covered']),(4,4,2,4))
        self.assertEqual((r['paired'],r['confirmed']),(4,4))
        self.assertGreater(r['unknown'],0)
        for k in ('complete','eligible','late_error_m_n','quiet','uncovered','paired_2s','verified'):
            with self.subTest(field=k),self.assertRaises(ValueError):
                reconcile([dict(panels[0],**{k:9999})]+panels[1:],self.clips,2)

    def test_write_once(self):
        with TemporaryDirectory() as tmp,patch.object(report,'collect',return_value=self.data):
            root = Path(tmp)
            (root/'plan.json').write_text('{}',encoding='utf8')
            out = root/'archive'
            report.publish(root,root,out)
            self.assertEqual(verify_files(out),1)
            self.assertEqual(reconcile(rows(out/'summary.csv'),self.clips,2),160)
            with self.assertRaises(FileExistsError):
                report.publish(root,root,out)
