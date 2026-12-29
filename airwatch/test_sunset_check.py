import csv
from pathlib import Path
import unittest

from .sunset_check import POLICIES


class SunsetReplay(unittest.TestCase):
    def test_transfer_accounting(self):
        path=Path(__file__).resolve().parents[1]/'docs'/'metrics'/'sunset_check.csv'
        with path.open(newline='') as f:
            rows=list(csv.DictReader(f,strict=True))
        self.assertEqual(tuple(r['policy'] for r in rows),POLICIES)
        ref=rows[0]
        for row in rows:
            r={k:int(v) for k,v in row.items() if k!='policy'}
            self.assertTrue(all(n>=0 for n in r.values()))
            self.assertEqual(r['reviewed'],r['scheduled']-r['ambiguous']-r['weak']-r['absent'])
            self.assertEqual(r['issued'],sum(r[k] for k in ('both','wrong','uncertain')))
            reasons=('absent','weak','ambiguous','pending','scale_rejected','weak_score','jump')
            self.assertEqual(r['scheduled'],r['issued']+sum(r[k] for k in reasons))
            for k in ('both','wrong','uncertain'):
                self.assertEqual(r[k],int(ref[k])+r['new_'+k]-r['lost_'+k])
