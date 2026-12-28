"""Report-minus-camera intervals with explicit position-time provenance.

One selected track and one clock domain per input window. All times in seconds.
The experiment assumes an independent bound on snapshot-to-position age, even
when the metadata is absent. Use required mode without a missing-data fallback.
"""
from dataclasses import dataclass
from math import isfinite

import numpy as np

from .timing_hints import Evidence,median


@dataclass(frozen=True)
class Calibration:
    clock: str
    generation: int
    jitter: float
    bias: float

    def __post_init__(self):
        if (type(self.clock) is not str or not self.clock or type(self.generation) is not int
                or self.generation<0 or any(type(x) not in (int,float) or not 0<=x<=1.
                                          for x in (self.jitter,self.bias))):
            raise ValueError('invalid external receiver calibration')


@dataclass(frozen=True)
class Reading:
    sample: str
    age: float | None
    state: str
    calibration: Calibration | None


def decode(sample,snapshot,tag,calibrations):
    """Join a single already delivered tag. Never infer freshness from receipt."""
    if (type(sample) is not str or not sample or type(snapshot) not in (int,float)
            or not isfinite(snapshot)):
        raise ValueError('invalid sample key or snapshot')
    def absent(reason):
        return Reading(sample,None,reason,None)
    if tag is None:
        return absent('missing')
    if not isinstance(tag,dict) or tag.get('sample')!=sample:
        return absent('unmatched')
    if tag.get('valid') is not True:
        return absent('invalid')
    if tag.get('source')!='position_epoch':
        return absent('wrong_source')
    clock,gen=tag.get('clock'),tag.get('generation')
    if type(clock) is not str or type(gen) is not int:
        return absent('uncalibrated')
    cal=calibrations.get((clock,gen))
    if not isinstance(cal,Calibration) or (cal.clock,cal.generation)!=(clock,gen):
        return absent('uncalibrated')
    epoch=tag.get('epoch')
    if type(epoch) not in (int,float) or not isfinite(epoch):
        return absent('invalid')
    # A signed reading can be slightly negative when clocks are offset.
    return Reading(sample,float(snapshot-epoch),'measured',cal)


@dataclass(frozen=True)
class Tags:
    """Packed readings. Group zero means no trusted measurement."""
    age: np.ndarray
    group: np.ndarray
    jitter: np.ndarray
    bias: np.ndarray


def pack(readings):
    ids=set()
    groups={}
    rows=[]
    for r in readings:
        if r.sample in ids:
            raise ValueError('deduplicate sample keys before fitting')
        ids.add(r.sample)
        c=r.calibration
        if r.state!='measured':
            rows.append((np.nan,0,0.,0.))
        elif c is None or r.age is None or not isfinite(r.age):
            raise ValueError('incomplete measured sample')
        else:
            rows.append((r.age,groups.setdefault(c,len(groups)+1),c.jitter,c.bias))
    if not rows:
        raise ValueError('empty window')
    age,group,jitter,bias=np.asarray(rows).T
    return Tags(age,group.astype(int),jitter,bias)


def compare(delta,speed,t,usable,tags,*,mode='shared',max_age=.8):
    """Use paired age differences so a stable clock offset cancels.

    For each late observation, bound its difference from every early
    observation. Median over early observations, then over late ones.
    This is an enclosure of timing effects, not a confidence interval.
    """
    if mode not in ('blind','independent','shared','required') or not 0<max_age<=5.:
        raise ValueError('invalid mode or age bound')
    if np.asarray(tags.group).dtype.kind not in 'iu':
        raise ValueError('expected integer clock groups')
    d,v,ts,ok,h,g,j,b=np.broadcast_arrays(
        np.asarray(delta,float),np.asarray(speed,float),np.asarray(t,float),
        np.asarray(usable,bool),np.asarray(tags.age,float),np.asarray(tags.group),
        np.asarray(tags.jitter,float),np.asarray(tags.bias,float))
    if (ts.ndim<1 or not 1<=ts.shape[-1]<=32 or not np.isfinite(ts).all()
            or (np.diff(ts,axis=-1)<=0).any() or (g<0).any()
            or np.any((g>0)&(~np.isfinite(h)|~np.isfinite(j)|~np.isfinite(b)
                             |(j<0)|(b<0)|(j>1)|(b>1)))):
        raise ValueError('invalid clock window')
    active=ok&np.isfinite(d)&np.isfinite(v)&(v>=8.)
    known=(g>0)&(mode!='blind')
    if mode=='required':
        active=active&known
    lower=np.where(known,np.maximum(0.,h-j-b),0.)
    upper=np.where(known,np.minimum(max_age,h+j+b),max_age)
    early=active&(ts>=1.3)&(ts<6.7)
    late=active&(ts>=9.3)&(ts<14.7)
    eligible=(early.sum(-1)>=3)&(late.sum(-1)>=3)
    use=early|late
    conflict=((lower>upper+1.e-10)&use).any(-1)
    def diff(a,b):
        return a[..., :,None]-b[...,None,:]
    lo,hi=diff(lower,upper),diff(upper,lower)
    if mode in ('shared','required'):
        # No cancellation across resets or different clock calibrations.
        match=(g[..., :,None]==g[...,None,:])&known[..., :,None]&known[...,None,:]
        same=match&use[..., :,None]&use[...,None,:]
        # A single common bias must explain all readings in a generation.
        # Each reading i permits b in [h_i-j_i-max_age, h_i+j_i].
        conflict|=(same&(diff(h-j,h+j)>max_age+1.e-10)).any(axis=(-2,-1))
        lo=np.where(match,np.maximum(lo,diff(h-j,h+j)),lo)
        hi=np.where(match,np.minimum(hi,diff(h+j,h-j)),hi)
    # Positive optical speed maps time bounds monotonically into metres.
    ratio=np.divide(d,v,out=np.zeros_like(d),where=active)
    relative=diff(ratio,ratio)
    keep=late&eligible[...,None]&~conflict[...,None]
    def reduce(bounds):
        center=median(relative+bounds,early[...,None,:]&keep[..., :,None])
        return median(np.where(keep,v,0.)*center,keep)
    a,c=reduce(lo),reduce(hi)
    return Evidence(np.minimum(a,c),np.maximum(a,c),eligible)
