"""Compare physical and learned screens on the same observable candidate vectors."""
import numpy as np

from .speed_gate import probability
from .speed_gate_train import logistic
from .split_scan import FIELDS
from .split_scan_trials import SETS,META,CASES,SIGNS,read
from .revision_trials import clips

LEVELS = (.005,.02,.05)
SCREENS = ('one','both','kinematic','camera','hit','blend','camera_one')


def prepare(x):
    """Exclude all scoring metadata before computing statistics."""
    if x.ndim!=2 or x.shape[1]!=len(FIELDS) or not np.isfinite(x).all():
        raise ValueError('invalid features')
    v = dict(zip(FIELDS,x.astype(float).T,strict=True))
    valid = v['sigma']>0.
    # Padded rows exist only to audit a legacy response outside this scan.
    sigma = np.maximum(.01,v['sigma'])
    magnitude = abs(v['distance'])
    margin = (magnitude-.75*v['speed'])/sigma
    other = v['other']/sigma
    simple = v['extra']==0
    z = v['z']
    energy = np.arcsinh(v['advantage']/8.)
    bend = np.arcsinh(v['bend'])
    clock = np.arcsinh(v['clock'])
    noise = np.log1p(v['scatter'])
    bank = np.column_stack((margin,np.minimum(margin,0.),np.maximum(margin-2.,0.),
                            z,np.minimum(z,5.),noise,energy,v['boundary']/sigma,
                            v['boundary']/sigma-z,np.minimum(v['pre'],4.),np.minimum(v['post'],4.),
                            ~simple,np.log1p(v['extra']),np.arcsinh(other),
                            np.arcsinh(abs(other)),v['separation'],np.arcsinh(v['accel']),
                            bend,clock,clock*bend,noise*energy))
    projection = v['projection']
    delta = v['change']
    gain = v['path_gain']
    lens = np.column_stack((np.arcsinh(projection),v['alignment'],np.arcsinh(gain),
                            np.arcsinh(v['level']),np.arcsinh(delta),
                            np.arcsinh(delta-projection),np.arcsinh(abs(delta-projection)),
                            np.arcsinh(v['level']-projection),np.log1p(v['optical_noise'])))
    # All variants require linked rays. Enforce image coherence for
    # alarm candidates even in the velocity/position feature ablation.
    active = valid & (projection>.3) & (gain>.15) & (v['alignment']>=.5)
    return active,simple,margin,bank,np.column_stack((bank,lens))


def gather(folder,split):
    role,start,n = SETS[split]
    examples = []
    labels = []
    for r in read(folder,split):
        if not start<=r['seed']<start+n or r['name'] not in clips(role):
            raise ValueError('wrong experiment partition')
        for s in SIGNS:
            a = r['arms'][s]
            examples.append(a)
            labels.append(s*r['size'])
    lengths = np.array([len(a) for a in examples])
    if len(lengths)!=n*len(clips(role))*len(CASES)*3:
        raise ValueError('incomplete set')
    a = np.concatenate(examples)
    return a,lengths,np.repeat(labels,lengths)


def train(folder):
    a,_,truth = gather(folder,'fit')
    x = a[:,len(META):]
    valid,simple,margin,kinematic,full = prepare(x)
    distance = x[:,FIELDS.index('distance')]
    positive = (a[:,META.index('early')]==0.) & (a[:,META.index('verified')]>0.) & (distance*truth>0.)
    hit = positive & (abs(distance-truth)<=5.)
    return dict(kinematic=logistic(kinematic[valid],positive[valid].astype(float)),
                camera=logistic(full[valid],positive[valid].astype(float)),
                hit=logistic(full[valid],hit[valid].astype(float)))


def scores(x,weights):
    active,simple,margin,bank,full = prepare(x)
    kinematic = probability(bank,weights['kinematic'])
    camera = probability(full,weights['camera'])
    hit = probability(full,weights['hit'])
    def mask(a,one=False):
        return np.where(active & (simple if one else True),a,-np.inf)
    return dict(one=mask(margin,True),both=mask(margin),kinematic=mask(kinematic),
                camera=mask(camera),hit=mask(hit),blend=mask(camera*hit),camera_one=mask(camera,True))


def owners(lengths):
    return np.repeat(np.arange(len(lengths)),lengths)


def calibrate(folder,weights):
    a,lengths,_ = gather(folder,'tune')
    idx = owners(lengths)
    best = {}
    for key,score in scores(a[:,len(META):],weights).items():
        peak = np.full(len(lengths),-np.inf)
        np.maximum.at(peak,idx,score)
        # The candidate threshold is per control history, across all
        # eligible epochs. Missing histories remain in the denominator.
        controls = np.sort(peak[::3])
        for alpha in LEVELS:
            rank = int(np.ceil((len(controls)+1)*(1.-alpha)))
            value = controls[rank-1]
            if not np.isfinite(value):
                raise ValueError('insufficient control responses')
            best[key,alpha] = float(value)
    return best


def first_pass(values,lengths,threshold):
    """First qualifying candidate. At one release, single precedes joint,
    and joint boundaries are in chronological order. Never select a later
    decision just because it has a larger statistic.
    """
    if len(values)!=sum(lengths) or not np.isfinite(threshold):
        raise ValueError('invalid candidate layout')
    idx = owners(lengths)
    pos = np.flatnonzero(values>threshold)
    out = np.full(len(lengths),len(values),int)
    np.minimum.at(out,idx[pos],pos)
    return out
