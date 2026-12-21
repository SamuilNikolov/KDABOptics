"""Quarantine only changed camera histories on an otherwise stationary array."""
from detect import Motion

class MaskedMotion(Motion):
    def __init__(self,source,state):
        if source.history or not source.adaptive:
            raise ValueError('isolation requires a fresh adaptive detector')
        super().__init__(source.threshold,source.min_area,True)
        self.kernel=source.kernel
        self.filter_method=type(source).denoise
        self.state=state

    def denoise(self,gray,old,delta,binary,edge):
        # Record fresh history as usual. No proposals from invalid history may
        # reach morphology, other views, the classifier or the motion tracker.
        for i in self.state.warming:
            x=i%3*edge;y=i//3*edge
            binary[y:y+edge,x:x+edge]=0
        self.filter_method(self,gray,old,delta,binary,edge)

def affected(previous,current):
    if previous[:2]!=current[:2] or previous[3:]!=current[3:]:return None
    a,b=previous[2],current[2]
    if len(a)!=6 or a.keys()!=b.keys():return None
    changed={i for i in range(6) if a[f'cam{i}']!=b[f'cam{i}']}
    # Otherwise there cannot be two unaffected cameras.
    return changed if 0<len(changed)<=4 else None

class Isolation:
    def __init__(self):
        self.until={}
        self.warming=set()
        self.retired=set()
        self.installed=False

    def install(self,tracker,paired_motion):
        if self.installed:return
        if paired_motion:
            gate=tracker.propose.detector
            gate.original=MaskedMotion(gate.original,self)
        else:
            for lane in tracker.lanes:lane.detector=MaskedMotion(lane.detector,self)
        self.installed=True

    def advance(self,iteration):
        self.warming={i for i,n in self.until.items() if iteration<n}
        return sorted(self.warming)

    def invalidate(self,changed,session):
        tracker=session.tracker
        for i in changed:self.until[i]=tracker.i+tracker.warmup
        if session.paired_motion:
            tracker.lenses=session.lenses
            tracker.propose.detector.lenses=session.lenses
        memory=tracker.tracker
        memory.active={k:q for k,q in memory.active.items() if q['cam'] not in changed}
        monitor=session.monitor
        if monitor.seen>=monitor.acquisition:self.retired.update(changed)
        for cache in (monitor.locks,monitor.votes,monitor.prev):
            for key in list(cache):
                if key[0] in changed:del cache[key]
