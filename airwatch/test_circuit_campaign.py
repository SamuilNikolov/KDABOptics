from copy import deepcopy
import unittest

from flight import Fleet
from .circuit_campaign import protocol,schedule,validate
from .circuit_controls import evaluate
from .circuit_report import aggregate,summarize
from .gap_evidence import Packet


class CampaignTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = protocol(Fleet(),2)
        cls.spec = dict(actor='C172P',condition='matched',hz=1,seed=0)
        cls.tracks = {'C172P':dict(cls.plan['tracks']['C172P'],period=30)}
        raw = [Packet(i,i,[25.*(i>=12),800.+i*6.,0.]) for i in range(-12,30)]
        cls.rows = evaluate(raw,cls.tracks['C172P'],1)

    def test_roster_balanced(self):
        jobs = list(schedule(self.plan))
        self.assertEqual(len(jobs),2*5*4*7)
        self.assertEqual(len(set(tuple(j.values()) for j in jobs)),len(jobs))
        for seed in (0,1):
            subset = [s for s in jobs if s['seed']==seed and s['hz']==5 and s['condition']=='matched']
            self.assertEqual(sum(self.plan['tracks'][s['actor']]['period'] for s in subset),3720)
        with self.assertRaises(ValueError):
            protocol(Fleet(),0)

    def test_inconsistent_receipts(self):
        validate(self.spec,self.rows,self.tracks)
        for change in (dict(tested=31),dict(adjusted=2),dict(seconds=20),dict(examples=[]),
                       dict(calibrated=-1),dict(phases={'unknown':1}),dict(invalid=1)):
            rows = deepcopy(self.rows)
            rows[-1].update(change)
            with self.subTest(change=change),self.assertRaises(ValueError):
                validate(self.spec,rows,self.tracks)
        rows = deepcopy(self.rows)
        rows[0]['examples'][0]['decision_s'] = 91.
        with self.assertRaisesRegex(ValueError,'recorded alarm'):
            validate(self.spec,rows,self.tracks)

    def test_normalize_by_wall_time_and_partition_settings(self):
        rows = [dict(self.spec,**r) for r in self.rows]
        summary = list(summarize(rows))
        self.assertEqual(len(summary),2*len(rows))
        for r in summary:
            self.assertEqual(r['seconds'],30)
            self.assertEqual(r['alarms_per_hour'],120.)
            self.assertEqual(r['guarded_lineup'],1)
        with self.assertRaisesRegex(ValueError,'duplicated'):
            aggregate(rows)
        other = dict(rows[0],seed=1,seconds=60,alarms=0,adjusted=0,phases={})
        result = aggregate([rows[0],other])
        self.assertEqual(result['alarms_per_hour'],40.)
        self.assertEqual(result['alarms_seed_min'],0.)
        self.assertEqual(result['alarms_seed_max'],120.)
        self.assertEqual(result['alarms_circuits'],1)
