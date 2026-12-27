"""Detect signed changes with differences of position sample tags and camera residuals."""
import json

import numpy as np

from . import relative_trials as trials
from .anchor_floor import projection,targets,MODEL as BASE
from .speed_gate import probability
from .speed_gate_train import logistic
from .split_scan_model import owners

MODEL = BASE.with_name('relative_clock.json')
METHODS = ('motion','optical','paired','repeat','learn','learn_repeat')
FIT = ('small','transfer')
TRAIN = ('standard','coarse','jump')
CALIBRATION = dict(nominal=('standard',),mixed=('standard','coarse','jump'),
                   faults=('standard','coarse','jump','slip'))
FEATURES = ('position','ray','uncertainty','alignment','distance','optical_distance',
            'relative','speed','change','time','gap','age','same_side','contrast',
            'excess','scatter','scatter_optical','repeated','dispersion','innovation')


def windows(rows,ns,tags):
    """Latest adjacent pair, then two before and two after a candidate boundary."""
    if (tags.shape!=(len(rows),) or np.isinf(tags).any() or np.any(ns<0)
            or ns.sum()!=len(rows) or ns.ndim!=1):
        raise ValueError('invalid relative clock track')
    ray,sigma,speed,active = projection(rows)
    order = owners(ns)
    ix = np.arange(1,len(rows))
    a,b = ix-1,ix
    dt = rows[b,2]-rows[a,2]
    ds = tags[b]-tags[a]
    valid = ((order[a]==order[b])&(rows[b,1]==0.)&active[a]&active[b]
             &(dt>=.25)&(dt<=4.5)&(ds>=-2.5)&(ds<=7.))
    v = .5*(rows[a,6:9]+rows[b,6:9])
    norm = np.linalg.norm(v,axis=1)
    valid &= norm>=.9*.5*(speed[a]+speed[b])
    delta = rows[b,3:6]-rows[a,3:6]
    along = (delta*v).sum(1)/np.maximum(1.,norm)
    motion = along-ds*norm
    # The unknown additive clock origin cancels. Use a fixed reference age
    # only for the small speed-change term, never the hidden age itself.
    diff = speed[b]-speed[a]
    optical = ray[b]-ray[a]+(dt-ds)*norm+.25*diff
    for size in (1,2):
        if size==1:
            j = np.flatnonzero(valid)
            span = j[:,None]
            weights = np.ones(1)
        else:
            j = np.flatnonzero(valid[:-2]&valid[1:-1]&valid[2:])+1
            span = j[:,None]+np.array([-1,0,1])
            weights = np.array([.5,1.,.5])
        end = j+size
        d,r = motion[span]@weights,optical[span]@weights
        gap = dt[span].max(1)
        age = (dt[span]-ds[span])@weights
        velocity = norm[j]
        change = np.linalg.norm(rows[j+1,6:9]-rows[j,6:9],axis=1)
        noise = np.sqrt((sigma[span]**2+sigma[span+1]**2).mean(1)/size)
        unit = np.sqrt((18.+2.*(.06*velocity)**2)/size+(.8*gap)**2+(.45*change)**2)
        align = r*np.sign(d)
        away = np.maximum(0.,abs(d)-align)
        support = np.minimum(abs(d),align)
        scatter = abs(motion[span[:,0]])+abs(motion[span[:,-1]])
        spread = abs(optical[span[:,0]])+abs(optical[span[:,-1]])
        if size==1:
            scatter.fill(0.)
            spread.fill(0.)
        x = np.column_stack((abs(d)/unit,align/noise,noise/unit,support/unit,abs(d),
                             align,abs(d)/velocity,velocity,change,dt[j],gap,abs(age),
                             (d*r>0.).astype(float),abs(d-r)/noise,away/unit,scatter/unit,
                             spread/noise,np.full(len(d),size),abs(age)*velocity/unit,
                             abs(d-velocity*age)/unit))
        yield size,end,d,r,unit,noise,x


def candidates(group,weights):
    size,end,d,r,unit,noise,x = group
    ok = (abs(d)>10.)&(d*r>0.)&(abs(r)>5.)
    low = np.minimum(abs(d)/unit,abs(r)/np.hypot(unit,.45*noise))
    if size==1:
        yield 'motion',np.where(abs(d)>10.,abs(d)/unit,0.),d
        yield 'optical',np.where(abs(r)>10.,abs(r)/noise,0.),r
        yield 'paired',np.where(ok,low,0.),d
    else:
        yield 'repeat',np.where(ok,low,0.),d
    p = probability(x,weights)
    yield ('learn' if size==1 else 'learn_repeat'),np.where(ok,p,0.),d


def streams(rows,ns,tags,weights):
    for w in windows(rows,ns,tags):
        for name,z,d in candidates(w,weights):
            yield name,w[1],z,d


def partition(root,panel,second):
    meta,rows,ns,tags = trials.read(root,panel,'dev')
    if len(ns)%54:
        raise ValueError('expected even number of matched groups')
    n = len(ns)//2
    start = int(ns[:n].sum())
    sl = slice(start,None) if second else slice(None,start)
    return targets(meta[sl]),rows[sl],ns[n:] if second else ns[:n],tags[sl]


def fit(root):
    matrices,labels = [],[]
    for panel in FIT:
        truth,rows,ns,tags = partition(root,panel,False)
        for key in TRAIN:
            for _,end,d,r,_,_,x in windows(rows,ns,tags[:,trials.CLOCKS.index(key)]):
                use = (abs(d)>10.)&(d*r>0.)&(abs(r)>5.)
                correct = truth['verified'][end]&(np.sign(d)*truth['current'][end]>10.)
                matrices.append(x[use])
                labels.append(correct[use])
    return logistic(np.concatenate(matrices),np.concatenate(labels))


def peaks(rows,ns,tags,weights):
    """One worst unshifted score per clip-seed group across all nine cases."""
    if len(ns)%27:
        raise ValueError('incomplete calibration group')
    who = owners(ns)
    out = {}
    for name,end,z,_ in streams(rows,ns,tags,weights):
        control = who[end]%3==0
        peak = np.zeros(len(ns)//27)
        np.maximum.at(peak,who[end][control]//27,z[control])
        out[name] = peak
    return out


def build(root):
    weights = fit(root)
    gathered = []
    for panel in FIT:
        _,rows,ns,tags = partition(root,panel,True)
        gathered.append({k:peaks(rows,ns,tags[:,trials.CLOCKS.index(k)],weights)
                         for k in CALIBRATION['faults']})
    cuts = {}
    for label,clocks in CALIBRATION.items():
        cuts[label] = {}
        for method in METHODS:
            values = np.concatenate([np.maximum.reduce([g[k][method] for k in clocks])
                                     for g in gathered])
            rank = int(np.ceil(.98*(len(values)+1)))
            cuts[label][method] = float(np.sort(values)[rank-1])
    return validate(dict(version=1,weights=weights,cuts=cuts))


def validate(spec):
    if spec['version']!=1:
        raise ValueError('unsupported relative clock model')
    w = spec['weights']
    for key in ('coef','mean','sd'):
        a = np.asarray(w[key],float)
        if a.shape!=(len(FEATURES),) or not np.isfinite(a).all() or (key=='sd' and (a<=0.).any()):
            raise ValueError('invalid fit')
    if not np.isfinite(w['intercept']):
        raise ValueError('invalid intercept')
    for group in CALIBRATION:
        for method in METHODS:
            z = spec['cuts'][group][method]
            if not np.isfinite(z) or z<0.:
                raise ValueError('invalid threshold')
    return spec


def freeze(root,path):
    model = build(root)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(model,f,allow_nan=False,separators=(',',':'))
        f.write('\n')
