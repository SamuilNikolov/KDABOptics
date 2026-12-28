"""Independent, exclusive track locks within one pair of synchronized views."""
from collections import Counter, deque

from .live_pair import BufferTracker, HZ, SLOTS, px
from .wing_trials import vote


def exclusive(counts):
    """Apply the 30-slot and 3:2 gate to competing claims on either eye."""
    return sorted(pair for pair,n in counts.items() if n>=30 and all(
        2*n>=3*m for other,m in counts.items() if other!=pair
        and (other[0]==pair[0] or other[1]==pair[1])))


def support(a,b,history):
    ids={d['track'] for _,left,_ in history for d in left}
    dst=b,[],dict(samples=[dict(slot=s,detections=right) for s,_,right in history])
    counts=Counter()
    for key in ids:
        src=a,[(s/HZ,r) for s,left,_ in history for r in left if r['track']==key],{}
        counts.update((key,r['track']) for _,r in px.matched(src,dst)[1])
    return counts


class GroupTracker:
    """Bind multiple unrelated pairs while keeping each local ID exclusive."""
    def __init__(self,a,b):
        self.lenses=(a,b)
        self.history=deque(maxlen=60)
        self.tracks={}
        self.last=-1
        self.next_vote=60

    def step(self,slot,left,right):
        if not self.last<slot<SLOTS:
            raise ValueError('duplicate or unordered exposure')
        for items in (left,right):
            if len({o['track'] for o in items})!=len(items):
                raise ValueError('duplicate identity')
        self.last=slot
        while self.next_vote<=min(180,slot):
            end=self.next_vote
            self.next_vote+=15
            window=[r for r in self.history if end-60<=r[0]<end]
            for key in exclusive(support(*self.lenses,window)):
                if any(a==key[0] or b==key[1] for a,b in self.tracks):
                    continue
                obj=BufferTracker(*self.lenses)
                obj.bind(end,key,window)
                self.tracks[key]=obj
        if slot<180:
            self.history.append((slot,left,right))
        outputs=[]
        for key,obj in self.tracks.items():
            prediction=obj.step(slot,left,right)
            matched=obj.matches[-1][0]==slot
            label=vote(*[r.get('model') for r in obj.matches[-1][1:]]) if matched else None
            outputs.append(dict(key=key,prediction=prediction,matched=matched,label=label))
        return outputs
