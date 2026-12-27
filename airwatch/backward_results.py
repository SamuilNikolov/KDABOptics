"""Paired signed outcomes at two hidden-age limits on the same scene histories."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import backward_model as model
from . import backward_alternate as alternate
from . import transient_results as previous
from .age_results import ratio
from .anchor_floor import targets
from .receiver_results import save
from .split_scan_model import owners

FOCUS = (('direction','both'),('worst','joint'),('short_standard','motion'),
         ('mixed_expanded','motion'),('mixed_expanded','confirm'),
         ('mixed_expanded','constrained'),('short_expanded','margin'))
KEYS = ('control','negative_control','ahead','behind','by6','within5')
TRANSFER = ('api','cross','stress','transfer','ramp','dynamic','cancel','small')


def masks(root):
    # The simulated speed and hidden lag below are for scoring strata only.
    role,start,n = alternate.SETS['test']
    study = model.study
    names = study.clips(role)
    shape = (n,len(names))
    equivalent = np.empty(shape)
    extended = np.empty(shape)
    fleet = study.Fleet()
    for j,name in enumerate(names):
        pos,_,frames,*_ = study.draw(name,start,root.parent/'Cadence836',fleet)
        when,amount = [],[]
        for i,seed in enumerate(range(start,start+n)):
            rng = np.random.default_rng(int(study.signature(['state_stamp',name,seed])[:16],16))
            d,offset,_,age = study.design('test',seed,name)
            when.append(frames[0]['t']+rng.uniform(4.5,9.5)+offset)
            amount.append(d)
            extended[i,j] = age if alternate.original_wide(seed) else alternate.design('test',seed,name)[3]
        t = np.asarray(when)
        speed = np.linalg.norm((pos(t+.05)-pos(t-.05))/.1,axis=1)
        equivalent[:,j] = np.array(amount)/np.maximum(.1,speed)
    idx = np.arange(equivalent.size*9)
    yield 'all',idx>=0
    for j,name in enumerate(study.CASES):
        yield name,idx%9==j
    for j,(lo,hi) in enumerate(study.base.SIZES):
        yield f'{int(lo)}_{int(hi)}',idx//90%4==j
    for aircraft in ('DA62','A320neo'):
        yield aircraft,np.array([s.endswith(aircraft) for s in names])[idx//9%len(names)]
    seconds = np.repeat(equivalent.ravel(),9)
    yield 'under_1s',seconds<1.
    yield '1_to_1.8s',(seconds>=1.)&(seconds<1.8)
    yield '1.8_to_2.8s',(seconds>=1.8)&(seconds<2.8)
    yield 'at_least_2.8s',seconds>=2.8
    yield 'upper_draw',np.repeat(extended.ravel()>1.8,9)


def flags(ns,truth,end,point):
    v = previous.evaluate(ns,truth,end,point)
    i = np.full(len(ns),len(end),int)
    np.minimum.at(i,owners(ns)[end],np.arange(len(end)))
    est = np.r_[point,0.][i].reshape(-1,3)
    y = np.r_[truth['current'][end],0.][i].reshape(-1,3)
    ahead,behind = v['supported'].T
    return dict(control=v['control'][:,0],negative_control=est[:,0]<0.,
                ahead=ahead,behind=behind,by6=v['by6'][:,1],within5=v['within5'][:,1],
                front_within5=v['within5'][:,0],error=v['error'][:,1],
                bias=behind*(est[:,2]-y[:,2]),delay=v['delay'][:,1],
                verified_side=v['true_side'][:,1],issued=v['issued'][:,1],
                wrong_sign=v['reversed'][:,1],early=v['quiet'][:,1],
                unverified=v['unverified'][:,1],all_correct=v['all_correct'][:,1])


def records(ds,spec,reference):
    meta,rows,_,ns = ds
    truth = targets(meta)
    return {(mode,key):flags(ns,truth,end,p)
            for mode,key,end,p in model.streams(rows,ns,spec,reference)}


def block(x):
    return x.reshape(10,-1).sum(1)


def summarize(v,ref,mask):
    n = block(mask)
    def count(x):
        return block(mask*x)
    def groups(x):
        return (mask&x).reshape(-1,9).any(1)
    out = dict(n=int(n.sum()),groups=int(groups(mask).sum()),
               control_groups=int(groups(v['control']).sum()))
    for key in KEYS:
        x = count(v[key])
        out[key] = int(x.sum())
        out[key+'_pct'],out[key+'_se'] = ratio(x,n)
        out[key+'_pp'],out[key+'_diff_se'] = ratio(x-count(ref[key]),n)
    for key in ('front_within5','verified_side','issued','wrong_sign','early','unverified','all_correct'):
        out[key] = int(count(v[key]).sum())
    for key,metric in (('error','mae_m'),('bias','bias_m'),('delay','delay_s')):
        out[metric],out[metric+'_se'] = ratio(count(v[key]),100.*count(v['behind']))
    shared = v['behind']&ref['behind']
    out['shared'] = int(count(shared).sum())
    out['gain_m'],out['gain_se'] = ratio(count(shared*(ref['error']-v['error'])),100.*count(shared))
    return out


def contrasts(a,b):
    out = dict(n=len(a['control']))
    for key in KEYS:
        gain,loss = block(a[key]&~b[key]),block(~a[key]&b[key])
        out[key+'_added'] = int(gain.sum())
        out[key+'_lost'] = int(loss.sum())
        out[key+'_pp'],out[key+'_se'] = ratio(gain-loss,np.full(10,len(a[key])//10))
    return out


def table(panel,values,subsets):
    ref = values['direction','both']
    for (mode,key),v in values.items():
        for name,mask in subsets:
            if name!='all' and (mode,key) not in FOCUS:
                continue
            yield dict(panel=panel,mode=mode,method=key,subset=name,**summarize(v,ref,mask))


def results(root,spec,reference,out,paired):
    subsets = list(masks(root))
    panels = [records(ds,spec,reference) for ds in alternate.panels(root)]
    rows,comparisons = [],[]
    for name,values in zip(('normal','extended'),panels,strict=True):
        rows.extend(table(name,values,subsets))
        for (mode,key),v in values.items():
            refs = [('direction','both')]
            if mode=='mixed_expanded':
                refs.extend([('mixed_standard',key),('short_expanded',key),
                             ('mixed_expanded','motion')])
            if mode=='short_expanded':
                refs.append(('short_standard',key))
            if mode=='mixed_standard':
                refs.append(('short_standard',key))
            for other,method in refs:
                if (other,method)==(mode,key):
                    continue
                comparisons.append(dict(panel=name,mode=mode,method=key,vs_mode=other,
                                        vs_method=method,**contrasts(v,values[other,method])))
    for (mode,key),v in panels[1].items():
        comparisons.append(dict(panel='extended_minus_normal',mode=mode,method=key,
                                vs_mode=mode,vs_method=key,**contrasts(v,panels[0][mode,key])))
    save(out,rows)
    save(paired,comparisons)


def transfer(root,spec,reference):
    for panel in TRANSFER:
        ds = model.prior.dataset(root,panel)
        values = records(ds,spec,reference)
        yield from table(panel,values,[('all',np.ones(len(ds[-1])//3,bool))])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    p.add_argument('--train',action='store_true')
    arg = p.add_mutually_exclusive_group(required=True)
    arg.add_argument('--paired',type=Path)
    arg.add_argument('--transfer',action='store_true')
    a = p.parse_args()
    if a.train:
        model.freeze(a.root,a.model)
    spec = model.validate(json.loads(a.model.read_text()))
    ref = model.prior.validate(json.loads(model.prior.MODEL.read_text()))
    if a.transfer:
        save(a.out,transfer(a.root,spec,ref))
    else:
        results(a.root,spec,ref,a.out,a.paired)
