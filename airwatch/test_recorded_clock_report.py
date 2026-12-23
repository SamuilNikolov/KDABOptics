from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import recorded_clock_report as report
from .check_archive import rows,verify_files
from .check_recorded_clock import reconcile
from .clock_recorded import BOUNDS,CASES,DURATIONS,score
from .recorded_clock_campaign import validate
from .reserve_protocol import write_once


def fixture(kind):
    data = []
    for case in CASES:
        for duration in DURATIONS:
            end = dict(status='ready',samples=int(duration*5)+1,from_s=14.64-duration)
            links = {(i,2.):kind for i in range(74)}
            fit = {b:dict(status='conditional',enu_m=[0.,0.,10.],interval_s=[-b,b],
                          shift_excludes_zero=False,position_score=0. if case=='noisy' else 5.)
                   for b in BOUNDS}
            if kind=='unavailable':
                fit = None
                end = dict(status='warming_up')
            data.extend(score(case,1,duration,end,fit,links,0.,15.67))
    validate({},data)
    return data


class RecordedClockReportTests(unittest.TestCase):
    def setUp(self):
        self.clips = ['WX_ReserveLight_departure_DA42','WX_Heavy_landing_DA62']
        self.data = []
        for seed,kind in enumerate(('verified','unknown','wrong','unavailable')):
            for name in self.clips:
                self.data.extend(report.pair(dict(seed=seed,clip=name),fixture(kind)))

    def test_bad_links_never_credited(self):
        panels = list(report.summarize(self.data))
        self.assertEqual(reconcile(panels,self.clips,4),320)
        row = next(r for r in panels if r['scope']=='all' and r['case']=='up10')
        self.assertEqual((row['raw'],row['confirmed'],row['paired'],row['within_5m']),(6,2,2,2))
        self.assertEqual((row['warmup'],row['wrong'],row['unknown']),(2,2,2))
        for k in ('valid','width_s_n','paired','windows','covers','up_error_m_n','raw'):
            with self.subTest(k=k),self.assertRaises(ValueError):
                reconcile([dict(panels[0],**{k:99})]+panels[1:],self.clips,4)

    def test_archive_roundtrip(self):
        with TemporaryDirectory() as tmp,patch.object(report,'collect',return_value=self.data):
            folder = Path(tmp)
            write_once(folder/'plan.json',{})
            out = folder/'tables'
            report.publish(folder,folder,out)
            self.assertEqual(verify_files(out),1)
            self.assertEqual(reconcile(rows(out/'summary.csv'),self.clips,4),320)
            with self.assertRaises(FileExistsError):
                report.publish(folder,folder,out)
