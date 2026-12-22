"""Fixtures for the final paired audit. No live reserve paths are used."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from . import reserve_audit as ra
from .reserve_protocol import identifier,write_once,read,digest
from .reserve_run import sequence,commit
from .test_weather_fleet import trial


def fixture():
    scene,left = trial()
    for f,t in zip(left,[1.,45.,20.]):
        f['compute_ms'] = t
    right = deepcopy(left)
    secondary = right[0]['observations'][1]
    secondary.update(model='DA62',visual_model='DA62')
    right[2]['observations'][0].update(model='DA42',visual_model='DA42')
    return 'test/clip','fixture',scene,dict(baseline=left,analyzer=right)


class AuditTests(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.plan = dict(candidate='test')
        self.index = dict(protocol=identifier(self.plan),clips={'test/clip':dict(group='fixture',actor='DA42')})

    def populate(self):
        for name,data in [('frozen',self.plan),('inputs',self.index)]:
            write_once(self.root/(name+'.json'),data)
        results = fixture()[-1]
        with redirect_stdout(StringIO()):
            receipt = sequence(self.plan,self.index,lambda clip,arm:results[arm],self.root)
        commit(self.root/'complete.json',receipt)

    def test_only_after_complete_and_only_once(self):
        with patch.object(ra,'bind',return_value=(self.plan,self.index)) as load, \
             patch.object(ra,'reference_scene',return_value=fixture()[2]):
            with self.assertRaises(ValueError):
                ra.audit('test',self.root,self.root)
            load.assert_not_called()
            self.populate()
            rows = ra.audit('test',self.root,self.root)
            self.assertEqual(len(rows),4)
            dest = self.root/'audit'
            receipt = read(dest/'receipt.json')
            self.assertEqual(receipt['results'],{p.name:digest(p) for p in dest.glob('*.csv')})
            self.assertEqual(receipt['inputs'],identifier(self.index))
            with self.assertRaises(ValueError):
                ra.audit('test',self.root,self.root)
            load.assert_called_once()

    def test_incomplete_or_modified_later_arm_prevents_any_scoring(self):
        self.populate()
        last = self.root/'observations/01.json'
        a = read(last)
        a['data']['frames'][0]['compute_ms'] = 201.
        a['sha256'] = identifier(a['data'])
        last.write_text(json.dumps(a),encoding='utf8')
        with patch.object(ra,'reference_scene') as reference:
            with self.assertRaisesRegex(ValueError,'differs from completed'):
                list(ra.completed_clips(self.root,self.index,self.root))
            reference.assert_not_called()

    def test_missed_and_withheld_are_distinct(self):
        out = ra.compare([fixture()])
        samples = {(r['arm'],r['role']):r for r in out['group']}
        row = samples['baseline','target']
        self.assertEqual((row['missed'],row['abstained'],row['correct'],row['wrong']),(1,1,1,0))
        self.assertEqual(row['paired'],2)
        self.assertEqual(row['paired_deg95'],60.)
        self.assertEqual(samples['analyzer','secondary']['missed'],2)
        self.assertEqual(len(out['errors']),1)
        self.assertEqual(out['errors'][0]['reference'],'DA62')
        self.assertEqual(sum(r['count'] for r in out['transitions']),6)
        self.assertEqual(sum(r['count'] for r in out['confusion']),5)
        self.assertEqual(len(out['timing']),4)
        for r in out['timing']:
            self.assertEqual((r['frames'],r['over_budget'],r['ms50']),(3,1,20.))

    def test_inconsistent_measurements_fail(self):
        for times in ([],[-1],[float('inf')]):
            with self.assertRaises(ValueError):
                ra.timing(times)
        for key,value in [('model','B739'),('visual_model','B739')]:
            record = fixture()
            record[-1]['analyzer'][0]['observations'][0][key] = value
            with self.assertRaisesRegex(ValueError,'visual type'):
                ra.compare([record])
        with self.assertRaises(ValueError):
            ra.compare([fixture(),fixture()])
