"""Shadow stereo policies for a persistent first-eye designation and lost second eye."""
from dataclasses import dataclass
import numpy as np

from .live_delivery import select_motion
from .live_group import support,exclusive
from .live_pair import BufferTracker
from .stereo_stream import causal
from .wing_trials import vote


@dataclass
class Proposal:
    slot: int
    key: tuple
    seed: list
    prediction: np.ndarray


def windows(group,traces,samples):
    """Read only completed two-second windows. Never assign a B track held by a peer."""
    key,first=select_motion(traces)
    if key is None:
        return {},[]
    proposals={}
    rows=[]
    # All original group locks have been determined by slot 180.
    reserved={b for a,b in group.tracks if a!=key[0]}
    for end in range(195,436,15):
        window=[(r['slot'],*r['views']) for r in samples if end-60<=r['slot']<end]
        a,b=key
        counts=support(*group.lenses,window)
        winners=[k for k in exclusive(counts) if k[0]==a]
        if len(winners)>1 or first>=end:
            raise ValueError('invalid original designation or exclusive vote')
        candidate=winners[0] if winners else None
        status='none'
        if candidate is not None:
            if candidate[1] in reserved:
                status='reserved'
            else:
                obj=BufferTracker(*group.lenses)
                obj.bind(end,candidate,window)
                pred=causal(*zip(*obj.points),end/30.)
                if pred is None:
                    status='no_fit'
                else:
                    status='fit'
                    proposals[end]=Proposal(end,candidate,window,pred)
        rows.append((end,len(window),sum(bool(x and y) for s,x,y in window),
                     sum(any(r['track']==a for r in x) for s,x,y in window),
                     sum(any(r['track']==b for r in y) for s,x,y in window),
                     counts[key],sum(v for k,v in counts.items() if k[0]==a),
                     b,candidate[1] if candidate else None,counts.get(candidate,0),status))
    return proposals,rows


def continuity(previous,proposal):
    """Heuristic for near-constant velocity flight. No external flight state."""
    if previous is None:
        return False
    slot,state=previous
    elapsed=(proposal.slot-slot)/30.
    if elapsed<=0. or elapsed>10.:
        return False
    pos,vel=state
    p,v=proposal.prediction
    error=p-pos-elapsed*vel
    return bool(np.linalg.norm(error[:2])<=15.+4.*elapsed and
                abs(error[2])<=5.+elapsed and np.linalg.norm(v-vel)<=10.)


def consider(policy,proposal,current,last_pair,last_fit):
    if policy not in ('replace','guard'):
        raise ValueError('unknown second-eye policy')
    if proposal.key[0]!=current[0]:
        raise ValueError('first eye cannot change')
    if proposal.key==current:
        return 'unchanged'
    if proposal.slot-last_pair<=15:
        return 'active'
    if policy=='guard' and not continuity(last_fit,proposal):
        return 'motion'
    return 'replace'


def follow(group,traces,samples,proposals,policy):
    """Reproduce the initial selection. Replace B only after an observed gap.

    Prediction history is not merged. The new track starts on a completed
    window and cannot emit results for the observations used to acquire it.
    """
    key,first=select_motion(traces)
    if key is None:
        return [],{},[]
    original=group.tracks[key]
    tracks=[original]
    answers={}
    log=[]
    obj=original
    last_pair=next(s for s,_,_ in reversed(original.matches) if s<=first)
    last_fit=None
    polls=iter(sorted(proposals))
    end=next(polls,None)
    for row in samples:
        s=row['slot']
        if s<first or s>435:
            continue
        while end is not None and end<=s:
            proposal=proposals[end]
            reason=consider(policy,proposal,obj.key,last_pair,last_fit)
            log.append((end,obj.key[1],proposal.key[1],last_pair,last_fit[0] if last_fit else None,reason))
            if reason=='replace':
                obj=BufferTracker(*group.lenses)
                obj.bind(end,proposal.key,proposal.seed)
                tracks.append(obj)
                last_pair=obj.matches[-1][0]
            end=next(polls,None)
        if obj is original:
            r=traces[key][s]
            pred,matched,label=r['prediction'],r['matched'],r['label']
        else:
            pred=obj.step(s,*row['views'])
            matched=obj.matches[-1][0]==s
            label=vote(*[r['model'] for r in obj.matches[-1][1:]]) if matched else None
        if matched:
            last_pair=s
        if pred is not None:
            last_fit=s,pred
        if s%3==0:
            answers[s]=(len(tracks)-1,pred,label)
    return tracks,answers,log
