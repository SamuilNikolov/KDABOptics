"""Hold common camera releases fixed in training. Then change the hidden-age mixture."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import bridge_mix_trials as study
from . import bridge_range as model
from . import bridge_range_stream as replay
from . import bridge_size_results as previous
from .age_results import ratio
from .bridge_range_results import radius
from .receiver_results import save
from .split_scan_model import owners

COMPARE = ('midpoint','original_projected','original_elapsed','wide_elapsed',
           'pooled_elapsed','pooled_projected','pooled_full')


def matched(a,b,f,g):
    """Same simulated trial, control status, comparison epoch and optical measurement."""
    na,nb = a[-1],b[-1]
    control_a,control_b = owners(na)%3==0,owners(nb)%3==0
    if (not np.array_equal(na[::3],nb[::3]) or
            not np.array_equal(a[1][control_a],b[1][control_b])):
        raise ValueError('different controls in the training comparison')
    if not np.array_equal(f['issued'][::3],g['issued'][::3]):
        raise ValueError('different matched control calls')
    _,i,j = np.intersect1d(f['index'],g['index'],return_indices=True)
    ra,rb = a[1][f['end'][i]],b[1][g['end'][j]]
    ok = (ra[:,2]==rb[:,2])&(ra[:,6:]==rb[:,6:]).all(1)
    return i[ok],j[ok]


def train(root,models):
    a,b = (module.data(root,'fit') for module in (study.base,study))
    f,t = model.observations(a,models)
    g,u = model.observations(b,models)
    i,j = matched(a,b,f,g)
    if not np.array_equal(f['index'][i],g['index'][j]):
        raise ValueError('unpaired training examples')
    def fit(x,y,idx):
        features = {k:x[k][idx] for k in ('design','x','level','speed','midpoint')}
        truth = {k:y[k][idx] for k in ('y','verified')}
        return model.base.fit(features,truth)
    return dict(narrow=fit(f,t,i),broad=fit(g,u,j),full_broad=model.base.fit(g,u))


def masks():
    _,start,n = study.SETS['tail']
    extra = np.array([study.design('tail',seed,name)[2]
                      for seed in range(start,start+n) for name in study.clips('test')])
    v = np.repeat(extra,9)
    idx = np.arange(len(v))
    yield 'all',v>=0.
    yield 'low_draw',v<=.6
    yield 'middle_draw',(v>.6)&(v<=2.8)
    yield 'above_draw',v>2.8
    for j,name in enumerate(study.CASES):
        yield name,idx%9==j
    for j,(lo,hi) in enumerate(study.broad.BINS):
        yield f'{int(lo)}_{int(hi)}',idx//90%len(study.broad.BINS)==j


def intervals(f,points,spec,old):
    p = points[replay.PRIMARY]
    c = old['calibration']['expanded']
    span = c['physical']
    width = radius(spec,replay.PRIMARY,'worst','group')
    yield 'group',p-width,p+width
    yield 'physical',f['level']-span*f['unit'],f['edge']+span*f['unit']
    yield 'envelope',*replay.conservative(f,p,span,width)


def diagnostics(f,t,s,p,mask,lo,hi):
    # Preserve all histories as the denominator, including episodes with no evidence.
    def blocks(x):
        return x.reshape(10,-1).sum(1)
    def per_arm(values):
        out = np.zeros(len(mask)*3,bool)
        out[f['index']] = values
        return out.reshape(-1,3)
    call = per_arm(hi< -10.)
    useful = per_arm((hi< -10.)&s['supported'])
    precise = per_arm((hi< -10.)&s['supported']&(abs(p-t['y'])<=5.)&(p< -10.))
    wrong = per_arm((hi< -10.)&~s['correct'])
    covered = per_arm((lo<=t['low']+1.e-7)&(hi>=t['high']-1.e-7))
    used = mask[s['group']]
    n = blocks(mask)
    counts = dict(raw_control=s['controls'],raw_supported=per_arm(s['supported'])[:,2],
                  control=call[:,0],supported=useful[:,2],precise=precise[:,2])
    out = dict(n=int(mask.sum()),issued=int(used.sum()),resolved=int(call[mask].sum()),
               wrong=int(wrong[mask].sum()),covered=int(covered[mask].sum()))
    for k,v in counts.items():
        out[k] = int((v&mask).sum())
        out[k+'_pct'],out[k+'_se'] = ratio(blocks(v&mask),n)
    out['coverage_pct'],out['coverage_se'] = ratio(
        blocks(covered.sum(1)*mask),
        blocks(per_arm(np.ones(len(p),bool)).sum(1)*mask))
    out['width_m'] = round(float((hi-lo)[used].mean()),4) if used.any() else ''
    return out,counts


def differences(a,b,mask):
    def blocks(x):
        return x.reshape(10,-1).sum(1)
    n = blocks(mask)
    out = dict(n=int(n.sum()))
    for key in a:
        gain = blocks(mask&a[key]&~b[key])
        loss = blocks(mask&~a[key]&b[key])
        out[key+'_added'] = int(gain.sum())
        out[key+'_lost'] = int(loss.sum())
        out[key+'_pp'],out[key+'_se'] = ratio(gain-loss,n)
    return out


def evaluate(root):
    models = model.base.detectors()
    old = model.base.validate(json.loads(model.base.MODEL.read_text()))
    spec = model.validate(json.loads(model.MODEL.read_text()))
    weights = train(root,models)
    size = {key:w['reg']['n'] for key,w in weights.items()}
    print(json.dumps(size),flush=True)
    amounts,bands,comparisons = [],[],[]
    history = {}
    subsets = list(masks())
    for panel in ('uniform','tail'):
        ds = study.data(root,panel)
        f,t = model.observations(ds,models)
        s = previous.flags(f,t)
        points = model.estimates(f,spec['weights'])
        proposed = {key:points[key] for key in COMPARE}
        for name,w in weights.items():
            pred,_ = model.base.estimates(f,w)
            for key in ('huber','elapsed'):
                proposed[name+'_'+key] = pred[key]
        for key,p in proposed.items():
            ref = (proposed['narrow_'+key[6:]] if key.startswith('broad_')
                   else proposed['original_projected'])
            for subset,mask in subsets:
                if subset!='all' and key not in ('original_projected','pooled_elapsed',
                                                 'narrow_elapsed','broad_elapsed'):
                    continue
                stats = previous.aggregate(f,t,s,mask,p,ref)
                amounts.append(dict(panel=panel,method=key,subset=subset,
                                    reference='narrow_'+key[6:] if key.startswith('broad_')
                                    else 'original_projected',**stats))
        for key,a,b in intervals(f,points,spec,old):
            for subset,mask in subsets:
                row,counts = diagnostics(f,t,s,points[replay.PRIMARY],mask,a,b)
                bands.append(dict(panel=panel,band=key,subset=subset,**row))
                if panel=='uniform':
                    history[key,subset] = counts
                else:
                    comparisons.append(dict(band=key,subset=subset,
                                            **differences(counts,history[key,subset],mask)))
    return amounts,bands,comparisons


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('intervals',type=Path)
    p.add_argument('paired',type=Path)
    a = p.parse_args()
    for path,rows in zip((a.out,a.intervals,a.paired),evaluate(a.root),strict=True):
        save(path,rows)
