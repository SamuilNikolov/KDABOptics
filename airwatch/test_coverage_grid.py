import csv
from datetime import datetime,timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from .coverage_grid import order,layout,collect,SHOTS,SKIES


class GridTests(unittest.TestCase):
    def test_all_configurations_once(self):
        source=[('trainer','sunset'),('arrival','cold-front')]
        planned=order(source)
        self.assertEqual(planned,order(source[::-1]))
        self.assertEqual(len(set(planned)),len(SHOTS)*len(SKIES)-2)
        self.assertFalse(set(planned)&set(source))
        rows=list(layout(source))
        self.assertEqual(sum(x['recorded'] for x in rows),2)
        self.assertEqual(sorted(r['plan_rank'] for r in rows if r['plan_rank']),list(range(1,len(planned)+1)))
        with self.assertRaises(ValueError):
            list(layout([*source,*source]))

    def test_stop_and_deadline(self):
        with TemporaryDirectory() as tmp,patch('airwatch.coverage_grid.subprocess.run') as launch:
            path=Path(tmp)
            now=datetime.now(timezone.utc)
            plan=[('trainer','sunset')]
            self.assertEqual(collect(plan,path,now,[],1),0)
            (path/'STOP').touch()
            with self.assertRaises(InterruptedError):
                collect(plan,path,now,[],1)
            launch.assert_not_called()

    def test_prespecified_queue(self):
        path=Path(__file__).resolve().parents[1]/'docs/metrics/weather_layout.csv'
        with path.open(newline='') as f:
            rows=list(csv.DictReader(f))
        source={(r['trajectory'],r['weather']) for r in rows if r['recorded']=='1'}
        self.assertEqual(len(source),29)
        self.assertEqual([{k:str(v) for k,v in row.items()} for row in layout(source)],rows)
        def contrasts(cells):
            return {tuple(sorted((s,t))) for a,s in cells for b,t in cells if a==b and s!=t}
        self.assertEqual(len(contrasts(source)),4)
        self.assertEqual(len(contrasts(source|set(order(source)[:2]))),10)
