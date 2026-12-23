"""Supplementary vector at a gate release, retaining the original decision and estimate."""
from collections import deque

import numpy as np

from .age_sensitivity import sensitivity
from .motion_noise import LENGTH,estimate

POLICY = 'cautious14_raw18'


class Readout:
    def __init__(self):
        self.times = deque(maxlen=LENGTH)

    def push(self,p,gate,release):
        """Call once immediately after gate.push, including inactive and unlinked reports."""
        if gate.method!=POLICY:
            raise ValueError('expected the fixed development release policy')
        rows = gate.history.rows
        if not rows or len(rows)==1:
            self.times.clear()
        if rows:
            self.times.append((p.stamp,p.available))
        if not release['active']:
            return None
        if release['source']=='level':
            return dict(status='level_unchanged')
        if len(rows)!=LENGTH or len(self.times)!=LENGTH:
            return dict(status='insufficient_history')
        t,u,x = (np.array(a)[None] for a in zip(*rows))
        stamp,exposure = (np.array(a)[None] for a in zip(*self.times))
        if not np.array_equal(t,stamp):
            return dict(status='different_history')
        if (not np.isfinite(exposure).all() or np.any((exposure<t)|(exposure-t>.065))
                or np.any(np.diff(exposure)<=0)):
            return dict(status='unsupported_exposure')
        try:
            fits,split,ratio = estimate(t,u,x,exposure)
            age = sensitivity(t,u,x,split[0],fits['persistent'][0])
        except (ValueError,np.linalg.LinAlgError,FloatingPointError):
            return dict(status='invalid_geometry')
        if (float(split[0])!=release['split_s']
                or not np.allclose(fits['linked'][0],release['right_up_m'],atol=1.e-6,rtol=0)):
            return dict(status='different_history')
        return dict(status='estimated',method='persistent',samples=LENGTH,
                    first_s=float(t[0,0]),last_s=p.stamp,split_s=release['split_s'],
                    right_up_m=fits['persistent'][0].tolist(),jitter_weight=float(ratio[0]),
                    age_sensitivity=age)
