import unittest

import numpy as np

from .check_joint_controls import reconcile
from .joint_controls import POLICIES,evaluate,replay,validate
from .joint_observer import Observer
from .rapid_report import controls
from .reserve_protocol import identifier
from .test_dose_grid import inputs
from .test_joint_change import packet


def stream():
    t,r,p = inputs(950)
    p[0,415:815,2] += 45.
    return [packet(s,ray if i not in (857,878) else None,x,int(i>=864))
            for i,(s,ray,x) in enumerate(zip(t,r,p[0],strict=True))]


class CircuitTests(unittest.TestCase):
    def test_overlap_boundary_and_epochs(self):
        data = stream()
        observed,answers = replay(data)
        observer = Observer()
        samples = [observer.push(a) for a in data]
        np.testing.assert_array_equal(observed,[r is not None for r,_ in samples])
        for k in POLICIES:
            np.testing.assert_array_equal(answers[k],[v[k] for _,v in samples])
        self.assertTrue(answers['change4'][417])
        self.assertFalse(observed[867])

    def test_archive_consistency(self):
        spec = dict(actor='A',seed='1',condition='original')
        results = list(evaluate(stream()))
        validate(spec,results,{identifier(spec):results[0]})
        data = [dict(spec,**r) for r in results]
        summary = list(controls(data))
        self.assertEqual(reconcile(data,summary,data[:1]),8)
        with self.assertRaises(ValueError):
            reconcile(data[:-1],summary,data[:1])
        summary[2]['episodes'] += 1
        with self.assertRaises(ValueError):
            reconcile(data,summary,data[:1])
