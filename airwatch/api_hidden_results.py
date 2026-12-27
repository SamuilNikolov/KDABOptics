"""First signed changes, estimate errors, and all-release lower limits at 1 Hz."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import api_hidden as model
from . import blind_direction as old
from . import relative_trials as previous
from .age_results import ratio
from .anchor_floor import targets
from .history_floor import credit,lower
from .receiver_results import save
from .split_scan_model import owners

PANELS = ('api','cancel','small','transfer','dynamic')


def data(root,panel):
    if panel=='ramp':
        from . import api_ramp_trials as ramps
        return ramps.data(root/'ApiRamp','test')
    if panel=='api':
        return model.study.data(root/'ApiHidden','test')
    study,folder = previous.study(panel,'test')
    return study.data(root/folder,'test')


def benchmarks(rows,x,ns):
    q = old.band.inputs(rows,x,ns)
    spec = old.validate(json.loads(old.MODEL.read_text()))
    part = next(c for k,c,_ in old.proposals(q,old.sources()) if k=='fit_pair')
    for mode in ('original','extended'):
        d = lower(part,spec['cuts'][mode]['fit_pair'])
        end = np.flatnonzero(abs(d)>10.)
        yield 'legacy',mode,end,d[end],part[0][end]


def evaluate(ns,truth,end,bound,estimate):
    if (len(ns)%27 or end.shape!=estimate.shape or (np.diff(end)<=0).any()
            or (end<0).any() or (end>=ns.sum()).any() or not np.isfinite(estimate).all()
            or (abs(estimate)<=10.).any()):
        raise ValueError('invalid declarations')
    who = owners(ns)[end]
    j = np.full(len(ns),len(end),int)
    np.minimum.at(j,who,np.arange(len(end)))
    def select(v):
        return np.r_[v,0.][j].reshape(-1,3)[:,1:]
    def any_hit(v):
        return np.bincount(who[v],minlength=len(ns)).reshape(-1,3)>0
    issued = (j<len(end)).reshape(-1,3)
    control = issued[:,:1]
    y = truth['current'][end]
    ok = (np.sign(estimate)*y>10.)&truth['verified'][end]
    point,actual = select(estimate),select(y)
    good = select(ok)>0
    supported = good&~control
    err = abs(point-actual)
    all_wrong = any_hit(~ok)
    result = dict(issued=issued[:,1:],control=np.broadcast_to(control,good.shape),
                  true_side=good,supported=supported,by6=supported&(select(truth['lag'][end])<=6.),
                  reversed=point*actual<0.,quiet=issued[:,1:]&(abs(actual)<=10.),
                  unverified=issued[:,1:]&(select(truth['verified'][end])==0.),
                  within5=supported&(err<=5.),error=err*supported,
                  all_correct=supported&~all_wrong[:,1:])
    if bound is not None:
        if (bound.shape!=end.shape or not np.isfinite(bound).all() or (abs(bound)<=10.).any()
                or (bound*estimate<=0.).any() or (abs(bound)>abs(estimate)+1.e-6).any()):
            raise ValueError('invalid signed limit')
        over = any_hit(abs(bound)>credit(bound,{k:v[end] for k,v in truth.items()})+1.e-6)
        result.update(over=over[:,1:],any_excess=over.any(1),bounded=supported&~over[:,1:])
    return result


def masks(panel,n):
    group = np.arange(n)
    yield 'all',np.ones(n,bool)
    if panel=='ramp':
        from . import api_ramp_trials as ramps
        for i,case in enumerate(ramps.CASES):
            yield '_'.join(case),group%9==i
        for i,shape in enumerate(ramps.SHAPES):
            yield shape,group%3==i
        for i,(lo,hi) in enumerate(model.study.SIZES):
            yield f'{int(lo)}_{int(hi)}',group//90%4==i
    if panel=='api':
        for i,case in enumerate(model.study.CASES):
            yield case,group%9==i
        for i,(lo,hi) in enumerate(model.study.SIZES):
            yield f'{int(lo)}_{int(hi)}',group//90%4==i
        role,start,count = model.study.SETS['test']
        draws = np.array([model.study.design('test',s,name) for s in range(start,start+count)
                          for name in model.study.clips(role)])
        offset,age = np.repeat(draws[:,[1,3]],9,axis=0).T
        for key,sel in (('short',age<.55),('nominal',(age>=.55)&(age<1.2)),('long',age>=1.2),
                        ('before',offset< -1.),('near',abs(offset)<=1.),('after',offset>1.)):
            yield key,sel&(group%9!=0)
    if panel=='cancel':
        yield 'aligned',group%9==4
    if panel=='dynamic':
        for i,shape in enumerate(previous.change.SHAPES):
            yield shape,group%9//3==i


def report(v,ref,mask,col):
    def blocks(x):
        return (x*mask).reshape(10,-1).sum(1)
    def groups(flag):
        return int(np.any((flag&mask).reshape(-1,9),axis=1).sum())
    denom = blocks(np.ones_like(mask))
    row = dict(histories=int(denom.sum()),groups=groups(mask),
               control_groups=groups(v['control'][:,0]))
    for k in ('issued','control','true_side','supported','by6','within5','all_correct',
              'reversed','quiet','unverified','over','bounded'):
        if k not in v:
            row[k] = ''
            continue
        x = blocks(v[k][:,col])
        row[k] = int(x.sum())
        if k in ('supported','control','within5'):
            row[k+'_pct'],row[k+'_se'] = ratio(x,denom)
            row[k+'_pp'],row[k+'_diff_se'] = ratio(x-blocks(ref[k][:,col]),denom)
    row['excess_groups'] = groups(v['any_excess']) if 'any_excess' in v else ''
    error = v['error'][:,col]
    row['mae_m'],row['mae_se'] = ratio(blocks(error),100.*blocks(v['supported'][:,col]))
    shared = v['supported'][:,col]&ref['supported'][:,col]
    row['shared'] = int(blocks(shared).sum())
    row['gain_m'],row['gain_se'] = ratio(blocks((ref['error'][:,col]-error)*shared),
                                         100.*blocks(shared))
    return row


def results(root,spec,panels=PANELS):
    model.validate(spec)
    for panel in panels:
        meta,rows,x,ns = data(root,panel)
        truth = targets(meta)
        records = {}
        for streams in (benchmarks(rows,x,ns),model.streams(rows,ns,spec)):
            for mode,key,*values in streams:
                records[mode,key] = evaluate(ns,truth,*values)
        selections = list(masks(panel,len(ns)//3))
        for (mode,key),stats in records.items():
            for subset,mask in selections:
                for col,sign in enumerate(('ahead','behind')):
                    row = report(stats,records['legacy','extended'],mask,col)
                    yield dict(panel=panel,subset=subset,mode=mode,method=key,sign=sign,**row)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    p.add_argument('--train',action='store_true')
    p.add_argument('--panels',nargs='+',choices=PANELS+('ramp',),default=PANELS)
    a = p.parse_args()
    if a.train:
        model.freeze(a.root,a.model)
    save(a.out,results(a.root,json.loads(a.model.read_text()),a.panels))
