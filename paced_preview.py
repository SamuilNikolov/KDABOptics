"""Optional fixed-interval preview of a live feed, using only complete source frames."""
from collections import deque
import math
from threading import Condition,Thread
from time import perf_counter

class Playout:
    def __init__(self,hz,delay_ms,edge=768,reserve=0.):
        if not (12<=hz<=60 and 0<=delay_ms<=180):raise ValueError('invalid preview timing')
        if not 256<=edge<=1536:raise ValueError('invalid preview size')
        self.period=1./hz
        self.delay=delay_ms/1000.
        if not 0<=reserve<=1:raise ValueError('reserve must be within one refresh interval')
        self.reserve=reserve
        # Each frame owns a 3 by 2 BGR atlas. Keep pending and current
        # references below 256 MiB even for a delayed 1536-pixel ring.
        self.pending=deque(maxlen=min(16,256*1024**2//(18*edge*edge)-1))
        self.current=None
        self.due=None
        self.skips=self.holds=self.samples=self.evicted=0
    def add(self,frame):
        if len(self.pending)==self.pending.maxlen:self.evicted+=1
        self.pending.append(frame)
    def select(self,now):
        if self.due is not None and now<self.due:return None
        previous=self.current
        gate=now-self.delay
        # In reserve mode, advance to a fresh complete exposure when available.
        # Keep the next one for the following tick unless the queue is ahead.
        if previous is not None and self.reserve and self.pending and self.pending[0].captured<=gate:
            gate=max(self.pending[0].captured,gate-self.period*self.reserve)
        while self.pending and self.pending[0].captured<=gate:
            self.current=self.pending.popleft()
        if self.current is None:return None
        if self.due is None:self.due=now
        missed=max(0,math.floor((now-self.due)/self.period))
        self.skips+=missed
        self.due+=(missed+1)*self.period
        self.samples+=1
        if self.current is previous:self.holds+=1
        return self.current

class PacedPreview:
    """One reader drains both transport slots independently from the display thread."""
    def __init__(self,sub,hz,delay_ms,edge=768,reserve=0.):
        self.sub=sub
        self.plan=Playout(hz,delay_ms,edge,reserve)
        self.live=True
        self.error=None
        self.condition=Condition()
        self.worker=Thread(target=self.pump,daemon=True)
    def __enter__(self):
        self.previous=self.sub.latest
        self.sub.latest=False
        self.worker.start()
        return self
    def __exit__(self,*_):
        self.live=False
        self.worker.join(2.)
        if self.worker.is_alive():raise RuntimeError('preview reader still active')
        self.sub.latest=self.previous
    def pump(self):
        try:
            while self.live:
                try:frame=self.sub.read(.15)
                except TimeoutError:continue
                with self.condition:
                    self.plan.add(frame)
                    self.condition.notify_all()
        except Exception as error:
            with self.condition:
                self.error=error
                self.condition.notify_all()
    def read(self,timeout=2.):
        limit=perf_counter()+timeout
        p=self.plan
        with self.condition:
            while True:
                if self.error is not None:raise self.error
                now=perf_counter()
                if now>=limit:raise TimeoutError('preview wait expired')
                if p.due is None or now>=p.due:
                    frame=p.select(now)
                    if frame is not None:return frame
                wake=limit
                if p.due is not None:wake=min(limit,p.due)
                elif p.pending:wake=min(limit,p.pending[0].captured+p.delay)
                self.condition.wait(max(0.,wake-now))
