from copy import deepcopy
from itertools import product
import unittest

from .joint_campaign import POSITIONS,VELOCITIES,SCALES,validate


class JointTests(unittest.TestCase):
    def test_baseline_and_matching(self):
        rows = [dict(position=p,case=v,scale=s,window_s=1.,threshold_mps=2.,opportunities=45,
                     verified=43,late=2,unverified=0,withheld=0,status={'verified':45},
                     votes=43,settled_votes=41,early=False,pending_early=False,
                     first_s=None,verified_s=None,settled_s=None,first_unverified=False,
                     error_p50=.3,error_p95=.9,expected_p50=0.)
                for p,v,s in product(POSITIONS,VELOCITIES,SCALES)]
        controls = {(0,'sample'):deepcopy([r for r in rows if r['position']=='noisy'])}
        spec = dict(seed=0,clip='sample')
        validate(spec,rows,controls)
        for index,k,v in [(0,'error_p50',.6),(-1,'votes',42),(-1,'verified',50),(-1,'settled_s',1.5)]:
            bad = deepcopy(rows)
            bad[index][k] = v
            with self.subTest(field=k),self.assertRaises(ValueError):
                validate(spec,bad,controls)
