"""Stress-calibrated camera screens for temporary age changes on a 1 Hz feed."""
import json

import numpy as np

from . import api_hidden as api
from . import api_hidden_results as past
from . import interface_trials as cross
from . import transient_trials as stress
from .aid_floor import take
from .history_floor import maxima
from .split_scan_model import owners

MODEL = api.MODEL.with_name('transient_guard.json')
DEVELOPMENT = ('api','small','transfer')
METHODS = ('old','physical','joint','anchor','agreement','both','persistent','penalty')
MODES = ('pool','worst','direction')


def dataset(root,panel):
    if panel=='cross':
        return cross.data(root/'InterfaceCross','test')
    if panel=='stress':
        return stress.data(root/'TransientAge','test')
    return past.data(root,panel)


def split(root,panel,tuning):
    if panel not in DEVELOPMENT:
        raise ValueError('not a training source')
    m,path = (api.study,'ApiHidden') if panel=='api' else past.previous.study(panel,'dev')
    ds = m.data(root/path,'dev')
    role,start,n = m.SETS['dev']
    if n%2 or len(ds[-1])!=n*len(m.clips(role))*27:
        raise ValueError('uneven split')
    i = np.arange(len(ds[-1])//3)
    return take(ds,(i>=len(i)//2)==tuning)


def train(root):
    x,y = [],[]
    for panel in DEVELOPMENT:
        q,truth,_,_ = api.prepare(split(root,panel,False))
        use = q['valid']&truth['verified']
        norm = np.hypot(q['unit'],.9*q['speed'])
        x.append(q['x'][use])
        y.append(((truth['current']-q['level'])/norm)[use])
    return api.band.fit_net(np.concatenate(x),np.concatenate(y))


def score(q,net):
    scale = np.hypot(q['unit'],.9*q['speed'])
    pred = api.band.quantiles(q['x'],net)
    a,b,c = (q['level'][:,None]+scale[:,None]*pred).T
    nearest = np.maximum(0.,a)+np.minimum(0.,c)
    z = np.maximum(0.,abs(nearest)-10.)/np.hypot(5.,.5*(c-a))
    return np.where(q['valid'],np.sign(nearest)*z,0.),b


def persistence(z,rows,ns):
    # Only contiguous usable comparisons from the same link may confirm.
    if not len(z):
        return z.copy()
    before = np.maximum(0,np.arange(len(z))-1)
    group = owners(ns)
    dt = rows[:,2]-rows[before,2]
    ok = ((rows[:,1]==0.)&(group==group[before])&(dt>=.25)&(dt<=2.5)
          &(z*z[before]>0.))
    return np.where(ok,np.sign(z)*np.minimum(abs(z),abs(z[before])),0.)


def proposals(rows,ns,base,net):
    q = api.transport.features(rows,ns)
    yield 'old',*score(q,base)
    z,p = score(q,net)
    y,speed = q['level'],q['speed']
    low = q['endpoint']
    physical = np.sign(low)*np.maximum(0.,abs(low)-10.)/q['unit']
    physical = np.where(q['valid'],physical,0.)
    yield 'physical',physical,y+.9*speed
    yield 'joint',z,p
    side = np.sign(z)
    # If the hidden lag can account for the entire level, abstain. In the
    # forward direction even zero extra age must still leave a discrepancy.
    feasible = side*low>10.
    agree = side*q['step']>10.
    yield 'anchor',np.where(feasible,z,0.),p
    yield 'agreement',np.where(agree,z,0.),p
    yield 'both',np.where(agree&feasible,z,0.),p
    yield 'persistent',persistence(z,rows,ns),p
    # A large return from a trough alone cannot make a strong result.
    limited = np.minimum(abs(z),np.maximum(0.,side*physical))
    yield 'penalty',side*limited,p


def peak(z,ns):
    control = owners(ns)%3==0
    magnitudes = np.where(control,z,0.)
    return np.column_stack([maxima(np.maximum(0.,sign*magnitudes),ns,9)
                            for sign in (1.,-1.)])


def cutoff(values,alpha):
    if values.ndim!=1 or not np.isfinite(values).all() or (values<0.).any():
        raise ValueError('invalid control maxima')
    rank = int(np.ceil((len(values)+1)*(1.-alpha)))
    if not 1<=rank<=len(values):
        raise ValueError('insufficient calibration groups')
    return float(np.sort(values)[rank-1])


def calibrate(records):
    cuts = {k:{} for k in MODES}
    for key in METHODS:
        a = [r[key] for r in records]
        pooled = cutoff(np.concatenate(a).max(1),.02)
        worst = max(cutoff(v.max(1),.02) for v in a)
        cuts['pool'][key] = [pooled,pooled]
        cuts['worst'][key] = [worst,worst]
        cuts['direction'][key] = [max(cutoff(v[:,i],.01) for v in a) for i in (0,1)]
    return cuts


def reference():
    source = api.validate(json.loads(api.MODEL.read_text()))
    return source['weights']['net'],source['cuts']['control']['tails']


def build(root):
    net = train(root)
    old,_ = reference()
    records = []
    for panel in DEVELOPMENT:
        _,rows,_,ns = split(root,panel,True)
        records.append({k:peak(z,ns) for k,z,_ in proposals(rows,ns,old,net)})
    return validate(dict(version=1,net=net,cuts=calibrate(records)))


def validate(spec):
    if spec['version']!=1:
        raise ValueError('unsupported model')
    source = json.loads(api.MODEL.read_text())
    source['weights']['net'] = spec['net']
    api.validate(source)
    for k in MODES:
        a = np.array([spec['cuts'][k][m] for m in METHODS],float)
        if a.shape!=(len(METHODS),2) or not np.isfinite(a).all() or (a<0.).any():
            raise ValueError('bad calibration')
    return spec


def freeze(root,path):
    spec = build(root)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,separators=(',',':'),allow_nan=False)
        f.write('\n')


def streams(rows,ns,spec):
    old,cut = reference()
    for name,z,point in proposals(rows,ns,old,spec['net']):
        modes = [('frozen',[cut,cut])] if name=='old' else []
        modes.extend((k,spec['cuts'][k][name]) for k in MODES)
        for mode,(ahead,behind) in modes:
            j = np.flatnonzero((z>ahead)|(z< -behind))
            yield mode,name,j,point[j]
