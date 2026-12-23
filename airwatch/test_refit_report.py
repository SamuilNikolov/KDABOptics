from itertools import product
import unittest

import numpy as np

from .check_refit import counts,reconcile,METHODS,CASES,PROFILES,CAMERA_PROFILES,CAMERA_CASES
from .refit_report import analytical,images,partition
from .refit_stats import NAMES,calibration,report,summarize
from .reserve_protocol import identifier
from .test_block_camera import silent,event


class RefitReportTests(unittest.TestCase):
    def test_station_and_missing_camera_window(self):
        self.assertEqual([partition(dict(replicate=i)) for i in range(4)],
                         ['calibration','calibration','transfer','transfer'])
        data = analytical([(dict(replicate=2,family='maneuver'),
                            dict(profiles=dict(nominal={'0':dict(early=True)})))])
        self.assertEqual(len(data),len(METHODS)*len(CASES))
        self.assertFalse(any(g[0,3] for g in data.values()))
        spec = dict(profile='quick')
        ref = silent()
        ref['side25']['methods']['robust45']['first'] = event()
        rows = {c:dict(state='silent') for c in CAMERA_CASES[3:]}
        rows['side25'] = dict(state='checked',original=event(),fit=dict(status='insufficient_history'))
        index = images([(spec,rows)],{identifier(spec):ref})
        a = index['image','transfer','quick',0,'side25',0,'original']
        b = index['image','transfer','quick',0,'side25',0,'means']
        self.assertEqual(a[0,NAMES.index('error')],1.)
        self.assertTrue(np.isnan(b[0,NAMES.index('error')]))

    def test_complete_camera_grid(self):
        group = np.zeros((288,len(NAMES)))
        group[:,NAMES.index('time')] = 1.
        group[:,NAMES.index('scale')] = 1.
        group[:,NAMES.index('raw')] = 1.
        group[:17,NAMES.index('quiet')] = 1.
        group[:10,NAMES.index('aligned')] = 1.
        groups = {('image','transfer',p,200 if c=='mixed' else 0,c,0,m):group
                  for p,c,m in product(CAMERA_PROFILES,CAMERA_CASES[3:],METHODS)}
        ref = [dict(scope='all',profile=p,case=c,method='robust45',stations=288,raw=288,
                    accurate=10,checked=17) for p,c in product(CAMERA_PROFILES,CAMERA_CASES[3:])]
        levels = {m:dict(multiplier=2.) for m in METHODS[1:]}
        table = list(report(groups,levels))
        self.assertEqual(reconcile('images',table,ref),57600)
        ref[-1]['accurate'] = 11
        with self.assertRaises(ValueError):
            reconcile('images',table,ref)

    def test_empty_and_invalid_coverage(self):
        a = np.zeros((20,len(NAMES)))
        a[:,NAMES.index('scale')] = 1.
        levels = dict(means=dict(multiplier=2.))
        row = dict(method='means',axis='vertical',**summarize(a,'means',np.zeros(20,bool),levels))
        self.assertEqual(counts(row),(20,0,0,0))
        row['covered'] = 1
        with self.assertRaises(ValueError):
            counts(row)
