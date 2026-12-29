"""Short 1 Hz histories with no lookahead and explicit first/confirmed responses."""
from dataclasses import dataclass

import numpy as np

from .transition_clock import METHODS as BASE,UNCERTAIN,MISSING,classify,evaluate

N=13                # 1 Hz receipt opportunities, nominal times 2..14 s
WINDOW=5
CHANGE=6            # nominal t = 8 s
PRE=CHANGE-(WINDOW-1)
HORIZON=N-CHANGE
CODES={-1:'B',0:'I',1:'A',2:'U',3:'M'}
RULES=('agree2','current_only','confirm','adjacent','either','recent')
CLOCKS=('primary','verified','sparse','gap','one_bad','shared')
SHIFTS=(-40,-25,25,40)


def plans():
    yield 'stable',0
    for shift in SHIFTS:
        yield 'onset',shift
        yield 'recovery',shift


def marks(age,extra,aux_noise,availability,primary,clock):
    """Return noisy age measurements. Auxiliaries can be independently absent."""
    if clock not in CLOCKS:
        raise ValueError('unknown clock')
    if clock=='primary':
        return primary.copy()
    x=age+aux_noise+(.0 if clock=='shared' else extra)
    if clock=='one_bad':
        x[:,CHANGE]+=.5
    if clock=='gap':
        x[:,CHANGE:CHANGE+3]=np.nan
    if clock in ('sparse','one_bad','shared'):
        x[availability<.4]=np.nan
    return x


def rolling(residual,speed,ok,frame,primary,tag):
    """An output is allowed only when three observations in its trailing five are usable."""
    args=(residual,speed,ok,frame,primary,tag)
    if (any(x.shape!=ok.shape for x in args) or ok.ndim!=2 or ok.shape[1]<WINDOW
            or ok.dtype!=np.dtype(bool)):
        raise ValueError('aligned two-dimensional arrays required')
    out=np.full((len(ok),ok.shape[1]-WINDOW+1,len(RULES)),MISSING,dtype=np.int8)
    for i in range(out.shape[1]):
        s=slice(i,i+WINDOW)
        good=ok[:,s].sum(1)>=3
        if not good.any():
            continue
        _,_,lo,hi,a=evaluate(*(x[good,s] for x in args))
        out[good,i,:-1]=a[:,[BASE.index(k) for k in RULES[:-1]]]
        # Require a second, different recent observation. A contradictory
        # decisive reading between two agreeing votes invalidates a restart.
        recent=classify(lo[:,-3:],hi[:,-3:])
        now=recent[:,-1]
        prev=np.where(recent[:,-2]<=1,recent[:,-2],recent[:,-3])
        out[good,i,-1]=np.where(now==MISSING,MISSING,np.where(now==prev,now,UNCERTAIN))
    return out


@dataclass(frozen=True)
class Response:
    pre_ok: np.ndarray
    pre_wrong: np.ndarray
    first: np.ndarray
    sustained: np.ndarray
    wrong: np.ndarray
    unresolved: np.ndarray
    missing: np.ndarray
    reverted: np.ndarray


def score(codes,event,metres):
    """Sustained time is the second consecutive correct report, never backdated."""
    if ((event,metres) not in set(plans()) or codes.ndim!=2 or codes.shape[1]!=PRE+HORIZON
            or not np.isin(codes,list(CODES)).all()):
        raise ValueError('bad timeline')
    pre=codes[:,:PRE]
    post=codes[:,PRE:]
    before=int(np.sign(metres)) if event=='recovery' else 0
    after=int(np.sign(metres)) if event=='onset' else 0
    bad=((pre<=1)&(pre!=before)).any(1)
    good=(pre==before).any(1)&~bad
    hit=post==after
    def first(x):
        return np.where(x.any(1),x.argmax(1),-1)
    t=first(hit)
    sustained=first(hit&np.column_stack([np.zeros(len(post),bool),hit[:,:-1]]))
    wrong=(post<=1)&~hit
    reversion=(wrong&(np.arange(HORIZON)>sustained[:,None])&(sustained[:,None]>=0)).any(1)
    return Response(good,bad,t,sustained,wrong.sum(1),(post==UNCERTAIN).sum(1),
                    (post==MISSING).sum(1),reversion)


def encode(a):
    if a.ndim!=2 or a.shape[1]!=PRE+HORIZON or not np.isin(a,list(CODES)).all():
        raise ValueError('invalid action')
    return np.array(list(CODES.values()),dtype='S1')[a+1].copy().view('S'+str(PRE+HORIZON)).ravel()


def decode(records):
    if any(len(r)!=PRE+HORIZON for r in records):
        raise ValueError('invalid trace length')
    lookup=np.full(256,127,dtype=np.int8)
    for n,s in CODES.items():
        lookup[ord(s)]=n
    encoded=np.frombuffer(b''.join(records),dtype=np.uint8).reshape(len(records),PRE+HORIZON)
    out=lookup[encoded]
    if (out==127).any():
        raise ValueError('unknown action')
    return out
