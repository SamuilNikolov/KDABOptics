"""Causal two-eye association and timing for a 30 Hz tower stream."""
from collections import deque

import numpy as np

from .joint_pair import opening, px
from .stereo_stream import causal

HZ=30
SLOTS=480


class BufferTracker:
    """Streaming equivalent of the buffered two-second acquisition rule.

    Consider completed windows even when the frame on a decision boundary
    is missing. Never publish a result for an absent or past exposure.
    """
    def __init__(self,a,b):
        self.lenses=(a,b)
        self.last=-1
        self.history=[]
        self.next_vote=60
        self.lock_slot=None
        self.key=None
        self.points=deque(maxlen=64)
        self.matches=[]

    def _pair(self,slot,left,right):
        a,b=self.lenses
        items=[o for o in left if o['track']==self.key[0]]
        if len(items)!=1:
            return
        t=slot/HZ
        src=(a,[(t,items[0])],{})
        candidates=(b,[],dict(samples=[dict(slot=slot,detections=right)]))
        rows=px.matched(src,candidates)[1]
        if not rows or rows[0][1]['track']!=self.key[1]:
            return
        self._add(slot,items[0],rows[0][1])

    def _add(self,slot,left,right):
        a,b=self.lenses
        u=a.rays([left['anchor_px']])[0][0]
        v=b.rays([right['anchor_px']])[0][0]
        point=px.pair.intersect(a.eye,u,b.eye,v).midpoint
        self.points.append((slot/HZ,point))
        self.matches.append((slot,left,right))

    def _acquire(self,end):
        history=[r for r in self.history if end-60<=r[0]<end]
        def eye(i):
            frames=[dict(slot=r[0]-end+60,detections=r[1+i]) for r in history]
            return self.lenses[i],[],dict(samples=frames)
        key=opening(eye(0),eye(1))
        if key is not None:
            self.bind(end,key,history)

    def bind(self,end,key,history):
        """Initialize from completed observations, never change an existing lock."""
        if self.key is not None or any(not end-60<=s<end for s,_,_ in history):
            raise ValueError('reassignment or invalid opening history')
        self.key=key
        self.lock_slot=end
        # Recompute the selected correspondences in one batch at lock.
        a,b=self.lenses
        records={s:d for s,left,_ in history for d in left if d['track']==key[0]}
        src=a,[(s/HZ,r) for s,r in records.items()],{}
        dst=b,[],dict(samples=[dict(slot=s,detections=right) for s,_,right in history])
        rows=[(round(t*HZ),r) for t,r in px.matched(src,dst)[1] if r['track']==key[1]]
        if len(rows)<30:
            raise ValueError('insufficient simultaneous support')
        u=a.rays([records[s]['anchor_px'] for s,_ in rows])[0]
        v=b.rays([r['anchor_px'] for _,r in rows])[0]
        mid=px.pair.intersect(a.eye,u,b.eye,v).midpoint
        self.points.extend((s/HZ,p) for (s,_),p in zip(rows,mid,strict=True))
        self.matches.extend((s,records[s],r) for s,r in rows)
        self.history.clear()

    def step(self,slot,left,right):
        if not self.last<slot<SLOTS:
            raise ValueError('duplicate or unordered exposure')
        for items in (left,right):
            if len({o['track'] for o in items})!=len(items):
                raise ValueError('duplicate optical identity')
        self.last=slot
        while self.key is None and self.next_vote<=min(180,slot):
            self._acquire(self.next_vote)
            self.next_vote+=15
        if self.key is None:
            if slot<180:
                self.history.append((slot,left,right))
            return None
        self._pair(slot,left,right)
        if not self.points or slot%3 or slot>435:
            return None
        return causal(*zip(*self.points),slot/HZ)


def assess(timing):
    """Slots, serials and every wall-clock stamp are measured independently."""
    rows=np.asarray(timing,float)
    if (rows.ndim!=2 or rows.shape[1]!=6 or len(rows)<2 or not np.isfinite(rows).all()
            or np.any(np.diff(rows[:,:2],axis=0)<=0)
            or np.any(rows[:,:2]%1) or rows[0,0]<0 or rows[-1,0]>=SLOTS
            or np.any(np.diff(rows[:,2:],axis=0)<=0)
            or np.any(np.diff(rows[:,2:],axis=1)<-1.e-4)):
        raise ValueError('invalid time history')
    slot,serial,captured,published,received,finished=rows.T
    n=len(rows)
    lag=(finished-captured)*1000.
    ms=1000./HZ
    def p95(delta):
        return round(float(np.percentile(1000.*delta,95)),2)
    return dict(frames=n,missing=SLOTS-n,serial_gaps=int(serial[-1]-serial[0]+1-n),
                duration_s=round(float(finished[-1]-captured[0]),4),
                output_hz=round(float((n-1)/(finished[-1]-finished[0])),2),
                render_p95_ms=p95(published-captured),read_p95_ms=p95(received-published),
                work_p95_ms=p95(finished-received),total_p95_ms=p95(finished-captured),
                late_33=int((lag>ms).sum()),late_100=int((lag>100.).sum()),
                max_ms=round(float(lag.max()),2))
