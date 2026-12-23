from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from .check_span_components import cells
from .component_batch import check, tasks
from .span_component_report import results, summarize
from .span_component_trial import CASES, feed_for


class TrialTests(unittest.TestCase):
    def test_control_and_direction(self):
        t = np.array([6.,7.,8.])
        p = np.tile([600.,800.,30.],(3,1))
        state = t,t,p,p-5,p/1000.,p*0,p*0,np.zeros(3,bool)
        for case,(h,d,delay) in CASES.items():
            for sign in (-1,1):
                feed = feed_for(state,case,sign)
                delta = np.array([.6*d,.8*d,h])*sign-delay*5.
                np.testing.assert_allclose(np.array(feed.points['A'])-p,
                                           [np.zeros(3),delta,delta],atol=1.e-6)

    def test_unknown_or_loud_control_costs_the_pair(self):
        def row(case,value,link):
            return dict(case=case,link=link,audit=dict(max_fraction=.2,max_deg=.01,
                        mean_range_bias_m=20.,visual_up_bias_m=1.),
                        span=dict(status='estimated',up=dict(estimate_m=value,
                                  base_m=2.,sensitivity_m=20.)))
        group = []
        for level,link in [(0.,'verified'),(5.,'verified'),(0.,'unknown')]:
            data = [row('noisy',level,'verified'),row('up10',10.,link)]
            group.append(list(results(dict(seed=0),data,'span','up',.1))[1])
        a = summarize(group,'span')
        self.assertEqual([a[k] for k in ('raw','confirmed','correct','paired','paired_inside')],
                         [3,2,2,1,0])
        item = dict(case='up10',method='span',axis='up',**a)
        self.assertEqual(cells(item,3)['unknown'],1)
        with self.assertRaises(ValueError):
            cells(dict(item,reversed=1),3)

    def test_worker_handover_requires_inventory(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertEqual([n for _,n,_,_ in tasks(root)],[1152,288,960])
            (root/'ramp860.err').touch()
            out = root/'ramp860.out'
            out.write_text('pending')
            self.assertFalse(check(root))
            out.write_text('Complete today')
            with self.assertRaises(ValueError):
                check(root)
