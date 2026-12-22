"""Measure the tradeoff between stationary clutter and slow traffic using cached observations."""
import argparse
import csv
from collections import defaultdict,deque
import numpy as np

from .recordings import WORK
from .score import table


class MotionGate:
    """Causal displacement over a short horizon, applied after classification."""
    def __init__(self,min_span=.035,min_px=3.,horizon=.75):
        self.span = min_span
        self.min_px = min_px
        self.horizon = horizon
        self.tracks = defaultdict(deque)

    def accept(self,t,key,x,y,width):
        if len(self.tracks)>128:
            self.tracks = defaultdict(deque,{k:q for k,q in self.tracks.items() if q and 0<=t-q[-1][0]<.5})
        q = self.tracks[key]
        if q and not 0<t-q[-1][0]<.36:
            q.clear()
        q.append((t,x,y,width))
        while q[0][0]<t-self.horizon or len(q)>128:
            q.popleft()
        if len(q)<4 or t-q[0][0]<.12:
            return False
        a = np.asarray(q)
        cut = max(2,len(q)//3)
        first = np.median(a[:cut,1:3],0)
        last = np.median(a[-cut:,1:3],0)
        return bool(np.linalg.norm(last-first)>=max(self.min_px,self.span*np.median(a[:,3])))


def benchmark(folder):
    with (folder/'associations.csv').open(encoding='utf8') as f:
        rows = list(csv.DictReader(f))
    out = []
    for clip in dict.fromkeys(r['clip'] for r in rows):
        from .recordings import STORE,Recording
        times = Recording(STORE/clip).scene
        data = [r for r in rows if r['clip']==clip]
        for px,ratio in [(0.,0.),(2.,.02),(3.,0.),(3.,.035),(4.,.035),(5.,.05)]:
            gate = MotionGate(ratio,px)
            counts = defaultdict(int)
            for r in data:
                ok = px==0 or gate.accept(times[int(r['frame'])],r['track'],float(r['x']),float(r['y']),float(r['width']))
                if ok:
                    counts[r['match']]+=1
                    if r['match']=='target':
                        counts['correct']+=int(r['reference']==r['prediction'])
                    elif r['match']=='unexplained':
                        counts['unexplained_calls']+=int(bool(r['prediction']))
            out.append(dict(clip=clip,min_px=px,relative=ratio,
                            **{k:counts[k] for k in ('target','correct','secondary','duplicate',
                                                     'edge','unexplained','unexplained_calls')}))
    table(folder/'gates.csv',out)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name',required=True)
    benchmark(WORK/parser.parse_args().name)
