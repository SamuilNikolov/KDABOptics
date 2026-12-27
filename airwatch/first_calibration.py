"""Calibrate signed first-report intervals on separate optical and timing histories."""
import json

import numpy as np

from . import blind_first as old
from . import small_hidden_trials as small
from .split_scan_model import first_pass

MODEL = old.MODEL.with_name('first_calibration.json')
PANELS = dict(old.PANELS,small=(small,'SmallHidden'))
METHODS = ('frozen','pooled','worst','stratified','optical','first','first_worst','first_optical')
GROUPS = {'stratified':4,'optical':4,'first_optical':4}


def observations(q,j,d,net):
    """Input requires only the past and current linked rows at the chosen indices."""
    x = q['features'][j]
    speed = q['base']['speed'][j]
    unit = q['unit'][j]
    pair = q['pair'][j]
    prediction = pair[:,None]+unit[:,None]*old.band.quantiles(x,net)
    return dict(pair=pair,unit=unit,features=x,speed=speed,ray=q['ray'][j],
                noise=q['sigma'][j],floor=d[j],prediction=prediction)


def extract(root,panel,split):
    study,folder = PANELS[panel]
    meta,rows,x,ns = study.data(root/folder,split)
    q = old.band.inputs(rows,x,ns)
    spec = old.band.base.validate(json.loads(old.band.base.MODEL.read_text()))
    weights = old.band.validate(json.loads(old.band.MODEL.read_text()))['weights']
    d = next(v for k,v,_ in old.band.base.limits(q['base'],spec,0) if k=='fit_pair')
    first = first_pass(abs(d),ns,10.)
    index = np.flatnonzero(first<len(d))
    j = first[index]
    if not q['active'][j].all():
        raise ValueError('ineligible trigger')
    obs = observations(q,j,d,weights['net'])
    # Outcome and grouping columns are used only to split, calibrate and score.
    labels = old.band.base.targets(meta)
    left,right = old.band.targets(labels)
    group = index//27
    nclip = len(study.clips(study.SETS[split][0]))
    return dict(obs,indices=index,seed=group//nclip,case=index//3%9,
                low=left[j],high=right[j],verified=labels['verified'][j],
                actual=labels['current'][j],lag=labels['lag'][j])


def learn(samples):
    def stack(key):
        return np.concatenate([a[key] for a in samples])
    target = (stack('actual')-stack('pair'))/stack('unit')
    ok = stack('verified')
    return old.band.fit_net(stack('features')[ok],target[ok])


def parts(obs,key,net):
    if key not in METHODS:
        raise ValueError('unknown model')
    pred = obs['prediction']
    if key.startswith('first'):
        z = old.band.quantiles(obs['features'],net)
        pred = obs['pair'][:,None]+obs['unit'][:,None]*z
    lo,mid,hi = pred.T
    cell = np.zeros(len(lo),int)
    if key=='stratified':
        cell = 2*(obs['speed']>=45.).astype(int)+(obs['floor']>0.)
    if key in ('optical','first_optical'):
        # At nominal 250 ms the age-centered ray includes a 600 ms allowance.
        # Does the 0–1.8 s extra-age sweep cross zero within one optical scale?
        a = obs['ray']-.60*obs['speed']-obs['noise']
        b = obs['ray']+1.20*obs['speed']+obs['noise']
        cell = 2*((a<=0.)&(b>=0.)).astype(int)+(obs['floor']>0.)
    return lo,mid,hi,np.hypot(5.,.5*(hi-lo)),cell


def cuts(samples,key,net):
    values,groups = [],[]
    for panel,obs in samples.items():
        part = parts(obs,key,net)
        score = old.nonconformity(obs,part)
        values.append((score,part[-1]))
        if key in ('worst','first_worst'):
            # A profile index can select a development subset only. There is
            # one fixed worst cutoff for all test inputs.
            group = obs['case']//3 if panel!='small' else obs['case']
            for k in np.unique(group):
                selected = score[group==k]
                if len(selected)>=30:
                    groups.append(old.threshold(selected))
    z,cell = (np.concatenate(v) for v in zip(*values,strict=True))
    pooled = old.threshold(z)
    if groups:
        return [max(0.,pooled,*groups)]
    return [max(0.,old.threshold(z[cell==k]) if (cell==k).sum()>=30 else pooled)
            for k in range(GROUPS.get(key,1))]


def build(root):
    training,calibration = [],{}
    for name,(study,_) in PANELS.items():
        obs = extract(root,name,'dev')
        train = obs['seed']<study.SETS['dev'][2]//2
        training.append({k:v[train] for k,v in obs.items()})
        calibration[name] = {k:v[~train] for k,v in obs.items()}
    net = learn(training)
    fixed = json.loads(old.MODEL.read_text())['transfer']['conditional']
    table = {key:fixed if key=='frozen' else cuts(calibration,key,net) for key in METHODS}
    return validate(dict(version=1,net=net,cuts=table))


def validate(spec):
    if spec['version']!=1:
        raise ValueError('unknown calibration')
    model = json.loads(old.band.MODEL.read_text())
    model['weights']['net'] = spec['net']
    old.band.validate(model)
    for key in METHODS:
        z = np.array(spec['cuts'][key],float)
        if z.shape!=(GROUPS.get(key,1),) or not np.isfinite(z).all() or (z<0.).any():
            raise ValueError('invalid widths')
    return spec


def intervals(obs,key,spec):
    lo,mid,hi,scale,cell = parts(obs,key,spec['net'])
    pad = scale*np.asarray(spec['cuts'][key])[cell]
    return lo-pad,mid,hi+pad


def freeze(root,path):
    spec = build(root)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,separators=(',',':'))
        f.write('\n')
