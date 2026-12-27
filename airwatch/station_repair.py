"""Test a one-time shared-delay estimate on a short, local recording."""
import json
from pathlib import Path

import numpy as np

from .station_gap import measure

MODEL = Path(__file__).resolve().parents[1]/'docs/metrics/pulse/station.json'


def calibration(path=MODEL):
    config = json.loads(path.read_text())
    cuts = dict(zip(config['counts'],config['cuts'],strict=True))
    if set(cuts)!={4,12,32} or not all(0.<cut<100. for cut in cuts.values()):
        raise ValueError('invalid station thresholds')
    return cuts


class Repair:
    """Freeze the first sufficiently long, closed interruption, if any."""
    def __init__(self,threshold,mode):
        if mode not in ('raw_gap','repair','supported','shrink') or not 0.<threshold<100.:
            raise ValueError('invalid repair mode')
        self.cut,self.mode = threshold,mode
        self.now,self.epoch = -np.inf,-np.inf
        self.gap = None

    def update(self,epoch,now,background,target):
        if (not np.isfinite([epoch,now]).all() or now<self.now or epoch<=self.epoch
                or not 0.<=now-epoch<=3.):
            raise ValueError('invalid release')
        self.now,self.epoch = now,epoch
        if self.gap is None:
            g = measure(background,now)
            if g is None or not g.closed or g.score<=self.cut:
                return 0.
            self.gap = g
        g = self.gap
        if epoch<(g.left+g.right)/2.:
            return 0.
        if self.mode=='supported':
            # A pulse already seen well inside the interruption is
            # contrary evidence for a common path.
            if any(a<=now and g.left+.04<t<g.right-.04 for a,t in target):
                return 0.
        d = g.right-g.left if self.mode=='raw_gap' else g.duration
        if self.mode=='shrink':
            d *= .65
        return min(.80,d)
