"""Physics, causality and split checks for optical trajectory corroboration."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from .freshness import Fix
from .freshness_trials import draw
from .ray_path import FIELDS,features,propagate
from .ray_path_eval import counts
from .ray_path_model import Models,calibrate,encode,fit,train
from .ray_path_trials import move,views
from .ray_path_stress import camera_fault,challenge
from .receiver_stream import ReceiverJoin,example,inspect_rays


def history(shift,moved):
    # Only about 10 percent of forward travel lies across the line of sight.
    # A 25 m translation is about 2.5 m in the camera's tangent plane.
    fix,link,samples = [],((1,None,(0.,0.,0.)),0.),[]
    for i,t in enumerate([0.,1.05,2.1,3.1,4.,5.]):
        base = 2000.+t*35.
        dx = shift if i>=3 else 0.
        f = Fix(t,t+.5,(base+dx,200.,0.),.6,(35.,0.,0.))
        ray = np.array([base+(dx if moved else 0.),200.,0.])
        ray /= np.linalg.norm(ray)
        fix.append((f,link,None))
        samples.append((t,(ray[1],-ray[0],0.),ray[1]))
    return fix,samples


class TestRayPath(unittest.TestCase):
    def test_nearly_radial_both_directions(self):
        for distance in (-25.,25.):
            original = features(*history(distance,False),3,distance)
            moved = features(*history(distance,True),3,distance)
            self.assertEqual(tuple(original),FIELDS)
            self.assertAlmostEqual(original['path_change'],0.)
            self.assertGreater(original['path_gain'],.60)
            self.assertEqual(original['coherence'],1.)
            self.assertLess(moved['path_gain'],0.)
            self.assertAlmostEqual(moved['level'],0.)
            self.assertEqual(moved['coherence'],0.)

    def test_only_one_position_anchor_enters_propagation(self):
        fixes = [f for f,_,_ in history(25.,True)[0]]
        route = propagate(fixes,2)
        for f,p in zip(fixes,route):
            np.testing.assert_allclose(p,[2000.+35.*f.t,200.,0.])
        bypass = [replace(f,point=(1.,2.,3.)) if i!=2 else f for i,f in enumerate(fixes)]
        self.assertEqual(route,propagate(bypass,2))

    def test_gap_and_wrong_association(self):
        rows,samples = history(-25.,False)
        samples[0] = None
        self.assertIsNotNone(features(rows,samples,3,-25.))
        for i in (1,2,3,5):
            local = list(samples)
            local[i] = None
            self.assertIsNone(features(rows,local,3,-25.))
        rows[2] = rows[2][0],None,None
        self.assertIsNone(features(rows,samples,3,-25.))
        with self.assertRaises(ValueError):
            features(rows,samples[:-1],3,-25.)

    def test_prefix_including_learned_checks(self):
        model = Models.load()
        for label in ('diamond','airbus'):
            tape = example(label,'cancellation')
            def run(data):
                return list(inspect_rays('DEMO',ReceiverJoin('DEMO').run(data),True))
            full = run(tape)
            prefix = run(tape[:-80])
            self.assertEqual(prefix,full[:len(prefix)])
            json.dumps(full,allow_nan=False)
            for r in full:
                self.assertEqual(r['image_checked'],'level' in r['path_checks'])
                if r['path'] is not None:
                    expected = model.accept([r['path'][k] for k in FIELDS])
                    self.assertEqual(set(expected),set(r['path_checks'])&{'logistic','paired'})
        self.assertTrue(any(r['path'] for r in full))

    def test_classifier_schema_and_binary_fit(self):
        self.assertEqual(encode([100.]*len(FIELDS)),[8.]*len(FIELDS))
        for invalid in ([],[float('nan')]*len(FIELDS)):
            with self.assertRaises(ValueError):
                encode(invalid)
        coef = fit([([1.],1,1.),([-1.],0,1.)])
        self.assertGreater(coef[0],0.)
        self.assertAlmostEqual(coef[-1],0.)
        with self.assertRaises(ValueError):
            fit([([1.],1,1.)])
        with tempfile.TemporaryDirectory() as tmp:
            model = Models.load()
            path = Path(tmp)/'test.json'
            model.write(path)
            self.assertEqual(Models.load(path),model)
            bad = json.loads(path.read_text())
            bad['fields'].reverse()
            path.write_text(json.dumps(bad))
            with self.assertRaises(ValueError):
                Models.load(path)

    def test_test_clips_excluded_from_fit_and_calibration(self):
        self.assertFalse(set(views('train'))&set(views('test')))
        self.assertFalse(set(views('calibrate'))&set(views('repeat')))
        with self.assertRaises(ValueError):
            train([dict(role='test')])
        with self.assertRaises(ValueError):
            calibrate([dict(role='repeat')],{})

    def test_camera_fault_preserves_time_and_label_order(self):
        name = 'cross_40_750'
        scene = draw(name,31,Path('.'),None)
        original = scene[5]
        for kind in ('step','ramp'):
            changed = move(scene,7.,25.,kind)
            self.assertEqual(changed[0],original[0])
            self.assertNotEqual(changed[-1],original[-1])
            for fault in ('early','late','mixed','slow'):
                test = camera_fault(scene,changed,fault)
                self.assertTrue(np.all(np.diff([f['t'] for f in test[2]])>0))
                self.assertTrue(all(a>=f['t'] for a,f in test[5]))
                self.assertEqual(len(test[3]),len(test[5]))
        with self.assertRaises(ValueError):
            move(scene,7.,25.,'unknown')

    def test_scoring_is_paired_and_no_retry(self):
        row = dict(early=False,verified=True,estimate=24.,delay=4.,accepted=['path'],x=None)
        other = dict(row,estimate=-24.)
        record = dict(size=25,arms={'0':dict(original=[]),
                      '1':dict(original=[row],step=[],ramp=[row]),
                      '-1':dict(original=[dict(other,verified=False),other],step=[],ramp=[])})
        result = dict(counts(record,Models.load()))['path']
        self.assertEqual((result['within5'],result['selective5'],result['wrong']),(1,0,1))
        record['arms']['0']['original'].append(row)
        self.assertEqual(dict(counts(record,Models.load()))['path']['signed'],0)

    def test_stress_replay_is_reproducible(self):
        name = 'cross_40_750'
        scene = draw(name,81,Path('.'),None)
        def replay():
            return list(challenge(scene,name,81,('clean','mixed','velocity')))
        self.assertEqual(replay(),replay())
