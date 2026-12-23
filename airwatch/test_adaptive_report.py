import unittest

from .adaptive_report import controls,exposure,trials,panels
from .check_adaptive import compare,exposure as audit,timing,COUNTS,METHODS


class SummaryTests(unittest.TestCase):
    def test_sample_shift_arms(self):
        spec = next(trials.tasks())
        r = trials.station(trials.Fleet(),spec,trials.design())
        main,groups = [],[]
        stations = panels([(spec,r)],main,groups)
        self.assertEqual(len(stations),1)
        self.assertEqual(len(main),12*2*11*41)
        self.assertEqual(len(groups),3*3*11*5)
        refs = {}
        for row in main:
            key = row['profile'],row['delay_ms'],row['axis'],row['size']
            if row['method']=='angle60':
                refs[key] = row
            compare(row,refs[key],1)
            timing({k:int(row[k]) for k in COUNTS})
        with self.assertRaises(ValueError):
            timing({k:(4 if k=='timing_only' else int(row[k])) for k in COUNTS})

    def test_control_margins(self):
        def dummy(spec):
            n = 3000 if spec['actor'] in ('C172P','DA42','DA62') else 4800
            q,e = (n*9//10,n*4//5) if spec['profile']=='both' else (n-5,n-15)
            return dict(packets=n,paired=q,eligible=e,methods={k:dict(
                peaks=0,only=0,active=1,starts=1,extra=0,clusters=1) for k in METHODS})
        plan,tasks = controls.design()
        data = list(exposure((s,dummy(s)) for s in tasks))
        self.assertEqual(audit(data),8370000)
        data[0]['starts_per_hour'] += .01
        with self.assertRaises(ValueError):
            audit(data)
