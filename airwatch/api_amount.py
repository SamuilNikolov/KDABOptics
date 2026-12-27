"""Estimate current signed displacement at the frozen extended detector's first alert."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import api_hidden as model
from . import api_hidden_results as study
from . import first_calibration as earlier
from .age_results import ratio
from .aid_distance import huber
from .history_floor import lower
from .receiver_results import save
from .split_scan_model import first_pass

MODEL = model.MODEL.with_name('api_amount.json')
WIDTH = 2*model.band.WIDTH+3


def inputs(dataset):
    meta,rows,x,ns = dataset
    old = study.old
    q = old.band.inputs(rows,x,ns)
    spec = old.validate(json.loads(old.MODEL.read_text()))
    part = next(part for key,part,_ in old.proposals(q,old.sources()) if key=='fit_pair')
    d = lower(part,spec['cuts']['extended']['fit_pair'])
    i = first_pass(abs(d),ns,10.)
    index = np.flatnonzero(i<len(d))
    j = i[index]
    transport = model.transport.features(rows,ns)
    if not transport['valid'][j].all():
        raise ValueError('unavailable optical input')
    z = np.column_stack((q['features'][j],transport['x'][j],d[j],q['pair'][j],
                         transport['endpoint'][j]))
    return dict(index=index,end=j,x=z,floor=d[j],pair=q['pair'][j],
                prior_scale=q['unit'][j],level=transport['level'][j],
                speed=transport['speed'][j],unit=np.hypot(transport['unit'][j],
                                                        .9*transport['speed'][j]))


def train(root):
    # The trigger is frozen before any API development seeds are used.
    data = model.study.data(root/'ApiHidden','dev')
    f = inputs(data)
    y = model.targets(data[0])['current'][f['end']]
    return validate(dict(version=1,weights=huber(f['x'],y-f['pair'])))


def validate(spec):
    w = spec['weights']
    if spec['version']!=1:
        raise ValueError('unsupported version')
    for k in ('center','sd','coef'):
        a = np.asarray(w[k],float)
        if (a.shape!=(WIDTH+int(k=='coef'),) or not np.isfinite(a).all()
                or k=='sd' and (a<=0.).any()):
            raise ValueError('invalid amount model')
    return spec


def estimates(obs,spec):
    w = validate(spec)['weights']
    old = earlier.validate(json.loads(earlier.MODEL.read_text()))['net']
    current = model.validate(json.loads(model.MODEL.read_text()))['weights']['net']
    z,raw,level = obs['x'],obs['pair'],obs['level']
    v,limit = obs['speed'],obs['floor']
    width = model.band.WIDTH
    prior = model.band.quantiles(z[:,:width],old)[:,1]
    new = model.band.quantiles(z[:,width:2*width],current)[:,1]
    mid = level+.9*v
    fitted = raw+w['coef'][0]+model.band.standardized(z,w)@w['coef'][1:]
    for key,d in (('pair',raw),('midpoint',mid),('prior',raw+obs['prior_scale']*prior),
                  ('neural',level+obs['unit']*new),('huber',fitted),
                  ('bracket',np.clip(fitted,level,level+1.8*v))):
        sign = np.sign(limit)
        yield key,sign*np.maximum(abs(limit),sign*d)


def metrics(obs,y,take,point):
    def blocks(v):
        return np.bincount(obs['index']//(12*10*27),weights=v*take,minlength=10)
    n = blocks(np.ones_like(y))
    err = abs(point-y)
    raw = abs(obs['pair']-y)
    row = dict(issued=int(n.sum()),within5=int(((err<=5.)&take).sum()))
    row['mae_m'],row['mae_se'] = ratio(blocks(err),100.*n)
    row['gain_m'],row['gain_se'] = ratio(blocks(raw-err),100.*n)
    row['within5_pct'],row['within5_se'] = ratio(blocks(err<=5.),n)
    row['within5_pp'],row['within5_diff_se'] = ratio(blocks(err<=5.)-blocks(raw<=5.),n)
    return row


def results(root,spec,panels):
    for panel in panels:
        data = study.data(root,panel)
        obs = inputs(data)
        labels = model.targets(data[0])
        y = labels['current'][obs['end']]
        eligible = (np.sign(obs['floor'])*y>10.)&labels['verified'][obs['end']]
        masks = dict(all=np.ones_like(y,bool),ahead=obs['floor']>0.,behind=obs['floor']<0.,
                     verified=eligible,unsupported=~eligible)
        if panel in ('api','ramp'):
            for key,condition in study.masks(panel,len(data[-1])//3):
                if key!='all':
                    masks[key] = condition[obs['index']//3]
        for key,point in estimates(obs,spec):
            for name,take in masks.items():
                yield dict(panel=panel,method=key,subset=name,**metrics(obs,y,take,point))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--train',action='store_true')
    p.add_argument('--model',type=Path,default=MODEL)
    p.add_argument('--panels',nargs='+',choices=study.PANELS+('ramp',),default=('api','ramp'))
    a = p.parse_args()
    if a.train:
        fitted = train(a.root)
        with a.model.open('x',encoding='utf8',newline='\n') as f:
            json.dump(fitted,f,allow_nan=False,separators=(',',':'))
            f.write('\n')
    save(a.out,results(a.root,json.loads(a.model.read_text()),a.panels))
