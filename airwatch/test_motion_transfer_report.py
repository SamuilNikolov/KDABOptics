from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from flight import Fleet
from . import check_motion_transfer as checks,motion_transfer_report as report
from .motion_protocol import design
from .score import table


class TransferReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = design()
        specs = list(report.sim.schedule.tasks())
        fleet = Fleet()
        def entries():
            for i in (0,17,321,338):
                spec = specs[i]
                row = report.sim.station(fleet,spec,'transfer917-archive-test','development')
                report.sim.validate(spec,row)
                yield spec,row
        cls.data = report.collect(entries(),cls.plan)

    def test_matching_and_conditional_errors(self):
        r = dict(time=2.,target=[25.,0.],branch=1,
                 vectors=dict(linked=[30.01,0.],aligned_average=[-25.,0.],persistent=[25.,5.]))
        base,reverse,change = list(report.score(r,True,False))
        self.assertFalse(base[1]['accurate'])
        self.assertTrue(base[1]['signed'])
        self.assertIsNone(reverse[-1])
        self.assertTrue(change[1]['accurate'])
        self.assertTrue(change[1]['aligned_average_gained'])
        self.assertTrue(change[1]['linked_gained'])
        for _,c,d in report.score(r,False,True):
            self.assertTrue(c['raw'])
            self.assertFalse(c['signed'])
            self.assertIsNone(d)
        r['time'] = 2.00001
        self.assertFalse(list(report.score(r,True,False))[-1][1]['accurate'])

    def test_serialize_and_check(self):
        anchor = self.data['summary']
        self.assertEqual(len(self.data['precision']),12)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'summary.csv'
            table(path,anchor)
            data = checks.rows(path)
            self.assertEqual(checks.reconcile(data,self.plan,2),1440)
            self.assertEqual(list(checks.contrasts(data,self.plan)),self.data['precision'])
        with self.assertRaises(ValueError):
            checks.reconcile(anchor[:-1],self.plan,2)
        with self.assertRaises(ValueError):
            checks.reconcile(anchor+anchor[:1],self.plan,2)

    def test_changed_outcomes(self):
        for k,v in [('raw',3),('error_n',3),('linked_gained',4),('early',-1),('signed',3),
                    ('error_p95',float('nan'))]:
            data = deepcopy(self.data['summary'])
            next(r for r in data if r['signed'])[k] = v
            with self.assertRaises(ValueError):
                checks.reconcile(data,self.plan,2)
