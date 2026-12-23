"""Score real packet intervals without interpolating positions or reviving optical locks."""
from collections import deque
from dataclasses import dataclass
import math

import numpy as np

from .integrity import Integrity
from .step_evidence import StepHistory


@dataclass(frozen=True)
class Packet:
    stamp: float
    available: float
    point: np.ndarray | None
    frame: int | None = None
    observation: dict | None = None
    epoch: int | None = None


def aligned(frames,feed,hz,report_id='A'):
    """Pair at the first exposure following each packet. A new lock starts a new epoch."""
    controller = Integrity(hz)
    cursor = epoch = 0
    active = None
    stamps = feed.stamps.get(report_id,())
    for i,frame in enumerate(frames):
        t = frame['t']
        obs = frame['observations']
        reports = feed.snapshot(t)
        checks = controller.step(t,obs,reports)
        # A reacquired track can have the same integer track ID. Compare the
        # retained link object as well. Never assign a new candidate from truth.
        if active is not None and not any(v is active for v in controller.links.values()):
            active = None
        candidate = None
        for o,r in zip(obs,checks,strict=True):
            if r['report_id']!=report_id:
                continue
            if r['support']=='competing' or r['status']=='report_gap':
                active = None
            elif 'residual' in r:
                link = controller.links[o['track']]
                if active is not link:
                    epoch += 1
                    active = link
                candidate = o
        while cursor<len(stamps) and stamps[cursor]<=t:
            stamp = stamps[cursor]
            point = feed.points[report_id][cursor]
            cursor += 1
            paired = point is not None and reports.get(report_id,{}).get('t')==stamp
            if point is None:
                active = None
            yield Packet(stamp,t,point,i,candidate if paired else None,epoch if paired else None)


def limits(hz):
    """Compare one or two missing reports with the strict reference.

    At 1 Hz allow at most one missing report and only for trajectory evidence.
    The two relaxed arms coincide there and are evaluated just once.
    """
    if hz not in (1,2,5,10):
        raise ValueError('unsupported report rate')
    return (1.5,2.25) if hz==1 else (1.5,2.25,3.25)


class GapScan:
    """Shared causal scan for nested gap budgets, one stream and motion order.

    Three consecutive fits provide one opportunity to test a local maximum.
    Whichever of those fits contains the longest gap sets the minimum budget.
    A missing fix is an explicit reset for every budget. Downstream callers
    should keep the interval (last_before_s, onset_s] rather than pretend a
    change happened exactly when the first displaced packet was received.
    """
    def __init__(self,hz,order=2,sigma_m=3.,rho=.9):
        self.hz = hz
        self.limits = limits(hz)
        self.model = StepHistory(hz,sigma_m,rho,order)
        self.model.max_gap = max(self.limits)/hz
        self.optical_gap = max(.75,1.5/hz)
        self.metadata = deque(maxlen=self.model.history.maxlen)
        self.fits = deque(maxlen=3)
        self.last = self.received = -math.inf

    def clear(self):
        self.model.history.clear()
        self.metadata.clear()
        self.fits.clear()

    def push(self,p):
        if (not math.isfinite(p.stamp) or not math.isfinite(p.available)
                or p.stamp<=self.last or p.available<p.stamp or p.available<self.received):
            raise ValueError('invalid packet chronology')
        if p.observation is not None and (p.frame is None or p.epoch is None):
            raise ValueError('optical observation requires frame and lock epoch')
        if p.point is not None and (np.shape(p.point)!=(3,) or not np.isfinite(p.point).all()):
            raise ValueError('invalid position')
        if p.point is None or p.stamp-self.last>self.model.max_gap:
            self.clear()
        self.last,self.received = p.stamp,p.available
        if p.point is None:
            return None
        self.metadata.append((p.frame,p.epoch))
        fit = self.model.step(p.stamp,p.point,p.observation)
        if fit is None:
            return None
        h = self.model.history
        split = self.model.before
        fit['last_before_s'] = h[split-1].t
        fit['bracket_s'] = h[split].t-h[split-1].t
        fit['fit_gap_s'] = max(h[i].t-h[i-1].t for i in range(1,len(h)))
        if fit['visual']['status']=='available':
            if fit['fit_gap_s']>self.optical_gap or len({epoch for _,epoch in self.metadata})!=1:
                fit.update(visual=dict(status='broken_link'),transverse_supported=False)
            else:
                fit.update(track=h[split].observation['track'],frames=[f for f,_ in self.metadata])
        self.fits.append(fit)
        if len(self.fits)<3:
            return None
        a,b,c = self.fits
        gap = max(item['fit_gap_s'] for item in self.fits)
        return dict(b,decision_s=p.available,scan_gap_s=gap,
                    budgets=tuple(g for g in self.limits if gap<=g/self.hz),
                    peak=bool(b['report_jump'] and b['score']>a['score'] and b['score']>=c['score']))


def scan(packets,hz,orders=(1,2)):
    """Collect only timing opportunities and peaks for short replay evaluation."""
    engines = {order:GapScan(hz,order) for order in orders}
    records = {(order,g):dict(opportunities=set(),found=[]) for order in engines for g in limits(hz)}
    for packet in packets:
        for order,engine in engines.items():
            event = engine.push(packet)
            if event:
                for budget in event['budgets']:
                    row = records[order,budget]
                    row['opportunities'].add(event['onset_s'])
                    if event['peak']:
                        row['found'].append(event)
    return records
