"""Count a false call once per episode, including all chances to issue it."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import bridge_review as review
from . import bridge_mix_results as mix
from . import review_control_trials as controls

delay = review.delay
MODEL = delay.MODEL.with_name('review_watch.json')
STAGES = (0.,*review.follow.HORIZONS)
METHODS = review.ABLATIONS
BUDGETS = ('one_per_thousand','five_per_thousand')
RULES = ('initial','last','any','fresh','twice','distinct','consecutive')
CALIBRATIONS = ('original','nominal','worst')


def models():
    return tuple(m.validate(json.loads(m.MODEL.read_text()))
                 for m in (review,delay,delay.previous,delay.base))+(delay.base.detectors(),)


def extract(ds,configs):
    spec,baseline,prior,old,detectors = configs
    f = next(v for k,v in delay.base.extract(ds,detectors) if k=='expanded')
    init = delay.predict(f,baseline['fit'])
    points = delay.previous.estimates(f,prior['weights'])
    hi = next(b for k,a,b in mix.intervals(f,points,prior,old) if k=='envelope')
    scores,cuts = init[0]['motion'],baseline['cuts']['motion']
    stages = {m:[(scores,cuts)] for m in METHODS}
    ends = [f['end']]
    for key,view in review.views(ds,f):
        ends.append(view['last'])
        for m in METHODS:
            w = spec['fits'][key][m]
            z,_,_ = review.predict(f,view,m,w,init)
            limits = {b:np.where(view['count']>0,w['cuts'][b],cuts[b]) for b in BUDGETS}
            stages[m].append((z,limits))
    return f,points[mix.replay.PRIMARY],hi< -10.,stages,np.column_stack(ends)


def freshness(ends,exposures):
    """A vote requires both another linked fix and a strictly newer camera exposure."""
    if (ends.shape!=exposures.shape or ends.ndim!=2 or not 1<=ends.shape[1]<=len(STAGES)
            or not np.isfinite(exposures).all() or not np.isfinite(ends).all()
            or (np.diff(ends,axis=1)<0).any()):
        raise ValueError('invalid follow-up sequence')
    mask = np.ones(ends.shape,bool)
    newest = np.maximum.accumulate(exposures,axis=1)
    mask[:,1:] = (np.diff(ends,axis=1)>0)&(np.diff(newest,axis=1)>1.e-9)
    return mask


def levels(scores,valid):
    """Each column depends only on that prefix. Zero can never exceed a cutoff."""
    if (scores.shape!=valid.shape or scores.ndim!=2 or not 1<=scores.shape[1]<=len(STAGES)
            or not np.isfinite(scores).all() or (scores<0.).any() or valid.dtype!=bool):
        raise ValueError('invalid review scores')
    initial,last,twice,distinct,consecutive = [np.zeros_like(scores,dtype=float) for _ in range(5)]
    initial[:,0] = scores[:,0]
    if scores.shape[1]==len(STAGES):
        last[:,-1] = scores[:,-1]
    updated = np.where(valid,scores,0.)
    latest = np.zeros(len(scores))
    for j in range(scores.shape[1]):
        if j:
            twice[:,j] = np.minimum(scores[:,j],scores[:,:j].max(1))
            distinct[:,j] = np.minimum(updated[:,j],updated[:,:j].max(1))
            consecutive[:,j] = np.minimum(updated[:,j],latest)
        latest = np.where(valid[:,j],scores[:,j],latest)
    return dict(initial=initial,last=last,any=scores,fresh=updated,
                twice=twice,distinct=distinct,consecutive=consecutive)


def normalized(allowed,stages,budget):
    z = np.column_stack([score/cuts[budget] for score,cuts in stages])
    return np.where(allowed[:,None],z,0.)


def candidates(ds,configs):
    f,p,ok,stages,ends = extract(ds,configs)
    fresh = freshness(ends,ds[1][ends,9])
    def generate():
        for method in METHODS:
            for budget in BUDGETS:
                ratios = normalized(ok,stages[method],budget)
                for name,x in levels(ratios,fresh).items():
                    yield method,budget,name,x
    return f,p,generate()


def decide(level,cut):
    if not np.isfinite(cut) or cut<0.:
        raise ValueError('invalid threshold')
    passed = level>cut
    return np.where(passed.any(1),passed.argmax(1),-1)


def calibrate(root,configs):
    cuts = {}
    for split in controls.SETS:
        ds = controls.data(root,split)
        f,_,rules = candidates(ds,configs)
        for method,budget,rule,x in rules:
            v = np.zeros(len(f['issued']))
            v[f['index']] = x.max(1)
            threshold = delay.cut(v,*delay.BUDGETS[budget])
            item = cuts.setdefault(method,{}).setdefault(budget,{}).setdefault(rule,{})
            item[split] = threshold
            print(split,method,budget,rule,round(threshold,5),int((v>threshold).sum()))
    return validate(dict(version=1,n=controls.N*len(controls.paired.clips('train'))*9,cuts=cuts))


def threshold(spec,method,budget,rule,calibration):
    if calibration not in CALIBRATIONS:
        raise ValueError('unknown calibration')
    c = spec['cuts'][method][budget][rule]
    return dict(original=1.,nominal=c['nominal'],worst=max(c.values()))[calibration]


def validate(spec):
    if spec['version']!=1 or spec['n']!=8064:
        raise ValueError('wrong calibration version or cohort')
    for m in METHODS:
        for b in BUDGETS:
            for k in RULES:
                c = spec['cuts'][m][b][k]
                if (set(c)!=set(controls.SETS) or
                        any(not np.isfinite(v) or v<0. for v in c.values())):
                    raise ValueError('invalid review threshold')
    return spec


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    spec = calibrate(a.root,models())
    with a.out.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,separators=(',',':'),allow_nan=False)
        f.write('\n')
