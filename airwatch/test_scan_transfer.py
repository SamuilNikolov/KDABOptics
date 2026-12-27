import unittest

import numpy as np

from .freshness_trials import draw
from .scan_transfer_results import frozen,subsets
from .scan_transfer_trials import FIRST,N,CASES,OFFSETS,SIZES,conditions,design
from .split_scan_model import SCREENS
from .revision_trials import clips


class ScanTransferTests(unittest.TestCase):
    def test_same_position_different_velocity(self):
        name = 'cross_40_750'
        scene = draw(name,FIRST,None,None)
        rows = list(conditions(scene,name,FIRST))
        self.assertEqual(tuple(r[0] for r in rows),CASES)
        self.assertEqual(len({r[1] for r in rows}),1)
        for i in (0,2):
            a,b = rows[i],rows[i+1]
            self.assertEqual(a[3:],b[3:])
            np.testing.assert_array_equal(a[2]['point'],b[2]['point'])
            self.assertGreater(np.linalg.norm(a[2]['velocity']-b[2]['velocity']),0.)

    def test_frozen_and_balanced(self):
        self.assertEqual(set(frozen()['cut']),set(SCREENS))
        self.assertEqual({design(FIRST+i) for i in range(12)},
                         {(m,d) for m in SIZES for d in OFFSETS})
        with self.assertRaises(ValueError):
            design(FIRST+N)
        for case,size,offset,mask in subsets():
            k = N*len(clips('test'))
            k *= len(CASES) if case=='all' else 1
            k //= len(SIZES) if size!='all' else 1
            k //= len(OFFSETS) if offset!='all' else 1
            self.assertEqual(int(mask.sum()),k)
            self.assertEqual(len(set(mask.reshape(N//12,-1).sum(axis=1))),1)
