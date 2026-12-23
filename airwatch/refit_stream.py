"""First-alert diagnostics on an uninterrupted 5 Hz link."""
from collections import deque
import math
import numpy as np

from .onset_refit import CLOCK,LENGTH,estimate


class History:
    """Do not resurrect pre-gap measurements, even on a reused track number."""
    def __init__(self):
        self.rows = deque(maxlen=LENGTH)
        self.key = None
        self.last = -math.inf

    def push(self,p,active):
        if not self.last<p.stamp<math.inf:
            raise ValueError('expected increasing timestamps')
        o = p.observation
        key = None
        if o is not None and p.point is not None and p.epoch is not None:
            key = (p.epoch,o['track'],tuple(o['eye_enu']))
        if key is None or key!=self.key or abs(p.stamp-self.last-.2)>.1000001:
            self.rows.clear()
        self.last,self.key = p.stamp,key
        if key is not None:
            self.rows.append((p.stamp,tuple(o['ray_enu']),np.asarray(p.point,float)-key[-1]))
        if not active:
            return None
        if len(self.rows)<LENGTH:
            return dict(status='insufficient_history',samples=len(self.rows))
        t,u,x = (np.array(a)[None] for a in zip(*self.rows))
        try:
            fits = estimate(t,u,x)
        except (ValueError,np.linalg.LinAlgError):
            return dict(status='invalid_geometry',samples=LENGTH)
        result = dict(status='measured',samples=LENGTH,first_s=float(t[0,0]),last_s=p.stamp,
                      timing_allowance_s=CLOCK)
        for key,fit in fits.items():
            components = 'report_enu_m' if key=='enu' else 'optical_right_up_m'
            result[key] = dict(split_s=float(fit['when'][0]),velocity_mps=fit['velocity'][0].tolist(),
                               uncalibrated_scale_m=float(fit['scale'][0]),
                               minimum_timing_only_m=float(fit['nearest'][0]),
                               width_timing_only_m=float(fit['width'][0]),
                               **{components:fit['value'][0].tolist()})
        return result
