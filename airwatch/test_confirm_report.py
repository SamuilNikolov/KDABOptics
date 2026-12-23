import unittest
from math import hypot
from unittest.mock import patch

from flight import Fleet
from . import confirm_protocol as protocol,confirm_measurements as sim
from . import check_confirmation as check
from .confirm_campaign import run
from .confirm_report import collect
from .pass_panels import labels
from .pass_schedule import tasks

METHODS = ('angle60','cautious14','cautious14_timed15x12')


class ConfirmationReportTests(unittest.TestCase):
    def test_validate_before_evaluation(self):
        with patch.object(protocol,'read',return_value={}),patch.object(protocol,'design',return_value={'x':1}), \
             patch.object(sim,'station') as evaluate:
            with self.assertRaisesRegex(ValueError,'changed prospective'):
                run('shifts',None,None)
            evaluate.assert_not_called()
        with patch.object(protocol,'read',return_value={}),patch.object(protocol,'design',return_value={}), \
             patch.object(protocol,'committed',side_effect=ValueError('uncommitted')), \
             patch.object(sim,'control') as evaluate:
            with self.assertRaisesRegex(ValueError,'uncommitted'):
                run('controls',None,None)
            evaluate.assert_not_called()

    def test_confirm_cells_without_drawing(self):
        data = []
        for s in sim.tasks('shifts'):
            maneuver = s['family']=='maneuver'
            r = dict(s,cell='/'.join(s['cell']),station_s='' if maneuver else '50',
                     ground_range_m='',range_m=1350.,aspect_deg=90.,speed_mps=36.,redraws=0)
            if maneuver:
                d,a,v = s['cell']
                r.update(ground_range_m=dict(near=1200,medium=2000,far=4000)[d],
                         aspect_deg=dict(approach=20,crossing=80,recede=160)[a],
                         speed_mps=dict(slow=35,fast=75)[v],height_m=150,lateral_mps2=3,period_s=12)
                r['range_m'] = hypot(r['ground_range_m'],r['height_m'])
            data.append(r)
        self.assertEqual(sum(check.inventory(data).values()),3220*3)
        data[-1]['period_s'] = 23.
        with self.assertRaisesRegex(ValueError,'off-grid'):
            check.inventory(data)

    def test_reduced_panels_on_development_inputs(self):
        fleet = Fleet()
        sample = []
        sizes = {}
        for f in ('circuit','maneuver'):
            s = next(x for x in tasks() if x['family']==f)
            r = sim.station(fleet,s,METHODS,'fixture-only','development')
            sample.append((s,r))
            sizes.update({(f,label):1 for label in labels(s,r)})
        tables = collect('shifts',sample,METHODS)
        summary,precision = tables['summary'],tables['precision']
        n = check.shifts(summary,tables['subgroups'],sizes,METHODS,dict(circuit=1,maneuver=1))
        self.assertEqual(n,2*9*2*3*19)
        check.precision(summary,precision,METHODS[-1])
        precision[-1]['high'] = .17
        with self.assertRaisesRegex(ValueError,'bounds'):
            check.precision(summary,precision,METHODS[-1])

    def test_control_counts_without_draws(self):
        def example(s):
            n = 4800 if s['actor'] in ('A320neo','B739') else 3000
            q = n*9//10 if s['profile']=='both' else n-5
            blank = dict(starts=0,active=0,jumps=0,levels=0,blocks=0,clusters=0)
            return dict(packets=n,paired=q,methods={m:blank for m in METHODS})
        tables = collect('controls',((s,example(s)) for s in sim.tasks('controls')),METHODS)
        self.assertEqual(check.exposure(tables['summary'],METHODS,60),16740000)
