"""Fit point corrections without changing first decisions or lower limits."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import aid_floor as aid
from . import aid_cycle_trials as cycle
from .age_results import ratio
from .history_floor import credit
from .receiver_results import save
from .split_scan_model import first_pass

MODEL = aid.MODEL.with_name('aid_distance.json')
WIDTH = dict(motion=14,joint=39)


def huber(x,y):
    if (x.ndim!=2 or y.shape!=(len(x),) or len(x)<2
            or not np.isfinite(x).all() or not np.isfinite(y).all()):
        raise ValueError('bad regression sample')
    center,sd = x.mean(0),np.maximum(.05,x.std(0))
    a = np.column_stack([np.ones(len(x)),np.clip((x-center)/sd,-5.,5.)])
    b = np.zeros(a.shape[1])
    penalty = np.eye(len(b))*.001*len(x)
    penalty[0,0] = 0.
    for _ in range(40):
        w = 1./np.maximum(1.,abs(y-a@b)/5.)
        new = np.linalg.solve((a.T*w)@a+penalty,a.T@(w*y))
        diff = abs(new-b).max()
        b = new
        if diff<1.e-7:
            break
    return dict(center=center.tolist(),sd=sd.tolist(),coef=b.tolist(),n=len(x))


def features(q):
    h,s,_ = q['verified']
    d,scale,_ = q['ray']
    z = q['features']
    sign = np.sign(h)
    extra = np.column_stack((abs(h),h,s,np.arcsinh(abs(h)/s),
                             sign*d/scale))
    # First nine columns of the fitted-motion summary precede optical terms.
    return dict(motion=np.column_stack((extra[:,:4],sign,z[:,16:25])),
                joint=np.column_stack((extra,z)))


def fit(folder):
    training = aid.partition(aid.study.data(folder,'dev'),True)
    weights = {}
    for mode in aid.MODES:
        q,labels,_ = aid.tables(training,mode)
        h,_,active = q['verified']
        y = credit(h,labels)-abs(h)
        weights[mode] = {k:huber(a[active],y[active]) for k,a in features(q).items()}
    return validate(dict(version=1,weights=weights))


def validate(model):
    if model['version']!=1:
        raise ValueError('changed schema')
    for mode in aid.MODES:
        for key,n in WIDTH.items():
            for label in ('center','coef','sd'):
                a = np.asarray(model['weights'][mode][key][label],float)
                if (a.shape!=(n+int(label=='coef'),) or not np.isfinite(a).all()
                        or label=='sd' and (a<=0.).any()):
                    raise ValueError('invalid parameters')
    return model


def predict(q,d,weights):
    h = q['verified'][0]
    if d.shape!=h.shape or not np.isfinite(d).all() or (d*h<0.).any() or (abs(d)>abs(h)+1.e-6).any():
        raise ValueError('inconsistent step direction')
    out = dict(original=h,midpoint=(h+d)*.5)
    for key,a in features(q).items():
        w = weights[key]
        z = np.clip((a-w['center'])/w['sd'],-5.,5.)
        change = w['coef'][0]+z@w['coef'][1:]
        out[key] = np.sign(h)*np.maximum(abs(d),abs(h)+change)
    return out


def errors(d,ns,truth,estimates):
    i = first_pass(abs(d),ns,10.)
    first = np.append(d,0.)[i].reshape(-1,3)
    fired = first!=0.
    excessive = np.zeros(len(ns),bool)
    np.logical_or.at(excessive,aid.owners(ns),(abs(d)>10.)&(abs(d)>credit(d,truth)+1.e-6))
    excessive = excessive.reshape(-1,3)
    mask = fired[:,1:]&~excessive[:,1:]&~fired[:,:1]
    y = np.append(truth['current'],0.)[i].reshape(-1,3)[:,1:]
    out = {}
    for name,x in estimates.items():
        e = abs(np.append(x,0.)[i].reshape(-1,3)[:,1:]-y)
        out[name] = (e,mask&(e<=5.),mask&(e<=10.))
    return mask,out


def report(scores,ok,assay,case,rule,cal):
    def blocks(z):
        return z.reshape(10,-1).sum(1)
    denom = blocks(np.ones_like(ok))
    reference = scores['original']
    for name,(e,hit,loose) in scores.items():
        n = int(ok.sum())
        gain,se = ratio(blocks(hit)-blocks(reference[1]),denom)
        # ratio returns percentages, so cancel that scaling for metre errors.
        good,gse = ratio(blocks((reference[0]-e)*ok),blocks(ok)*100.)
        yield dict(study=assay,case=case,screen=rule,calibration=cal,estimate=name,
                   opportunities=ok.size,supported=n,within5=int(hit.sum()),within10=int(loose.sum()),
                   mae_m=round(float(e[ok].mean()),4) if n else '',
                   p90_m=round(float(np.percentile(e[ok],90)),4) if n else '',
                   within5_gain_pp=gain,within5_gain_se=se,mae_reduction_m=good,
                   mae_reduction_se=gse)


def results(root,model):
    spec = aid.validate(json.loads(aid.MODEL.read_text()))
    for assay,source,folder in (('persistent',aid.study,'Aids'),('dynamic',cycle,'AidCycle')):
        test = source.data(root/folder,'test')
        for j,case in enumerate(source.CASES):
            mode = aid.equipment(case) if assay=='persistent' else 'both'
            take = np.arange(len(test[-1])//3)%len(source.CASES)==j
            meta,rows,x,ns = aid.take(test,take)
            q = aid.extract(rows,x,ns,mode in ('clock','both'))
            labels = aid.targets(meta)
            for stress in ([False,True] if mode=='both' else [False]):
                limits = aid.limits(q,spec,mode,0,stress)
                for screen in ('verified','learn_step'):
                    d = limits[screen]
                    estimates = predict(q,d,model['weights'][mode])
                    ok,scores = errors(d,ns,labels,estimates)
                    cal = 'stress' if stress else 'nominal'
                    yield from report(scores,ok,assay,case,screen,cal)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--freeze',type=Path)
    a = p.parse_args()
    if a.freeze:
        model = fit(a.root/'Aids')
        with a.freeze.open('x',encoding='utf8',newline='\n') as file:
            json.dump(model,file,indent=2,allow_nan=False)
            file.write('\n')
    else:
        model = validate(json.loads(MODEL.read_text()))
    save(a.out,results(a.root,model))
