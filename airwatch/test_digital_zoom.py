import unittest
import numpy as np

from .check_zoom import check
from .digital_zoom import MODES,SHOTS,SKIES,magnification,plan,warp
from .zoom_summary import phase,group,sample


class ZoomExperiment(unittest.TestCase):
    def test_design(self):
        cells=list(plan())
        self.assertEqual(len(cells),45)
        self.assertEqual(set(cells),{(k,s,m) for k in SHOTS for s in SKIES for m in MODES})
        for i in range(0,45,3):
            self.assertEqual(len({k[:2] for k in cells[i:i+3]}),1)

    def test_geometry(self):
        z=[magnification(i) for i in range(480)]
        self.assertEqual((min(z),max(z)),(1.,1.25))
        self.assertTrue((np.diff(z[:181])>=0.).all())
        self.assertTrue((np.diff(z[300:])<=0.).all())
        self.assertTrue(all(x==1.25 for x in z[180:301]))
        self.assertTrue(all(x==1. for x in z[:91]+z[390:]))
        center=(639.5,359.5)
        transform=warp(center,1.25)
        np.testing.assert_allclose(transform@[*center,1.],[*center,1.])
        np.testing.assert_allclose(transform@[40.,0.,0.],[50.,0.,0.])
        self.assertEqual(phase(6.),'hold')
        self.assertEqual(phase(13.),'after')

    def test_missing_arms(self):
        item=dict(mode='trim',sha='a',tick=1)
        for rows in [[item],[item,item]]:
            with self.assertRaises(ValueError):
                group(rows,'tick',lambda r:True)
        self.assertEqual(sample([.01,.02,.03,.04],.5),20.)
        self.assertIsNone(sample([],.95))

    def test_aggregates(self):
        self.assertEqual(check(),128)
