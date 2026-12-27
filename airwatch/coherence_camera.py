"""Paired incremental camera evidence across timing, geometry and displacement strata."""
import argparse
import csv
from pathlib import Path

import numpy as np

from . import coherence_report as report
from . import coherence_run as run
from . import coherence as model


def geometry(cache):
    """Use nominal synthetic motion only for post-hoc grouping, never as a predictor."""
    fleet = run.base.Fleet()
    rows = []
    for name in run.base.VIEWS:
        position,eye,frames,*_ = run.base.draw(name,run.schedule(run.CAL_END)[0],cache,fleet)
        t = frames[0]['t']+np.arange(4.,10.,.25)
        velocity = (position(t+.05)-position(t-.05))/.1
        ray = position(t)-eye
        speed = np.linalg.norm(velocity,axis=1)
        distance = np.linalg.norm(ray,axis=1)
        if np.any(speed<=0) or np.any(distance<=0):
            raise ValueError('undefined geometry')
        transverse = np.linalg.norm(np.cross(velocity,ray),axis=1)/(speed*distance)
        rows.append((float(np.median(transverse)),float(np.mean(speed))))
    return np.asarray(rows)


def groups(fraction,sizes):
    if fraction.shape!=sizes.shape or not np.all((fraction>=0)&(fraction<=1)):
        raise ValueError('invalid projected motion')
    yield 'all',np.ones(len(sizes),bool)
    yield 'below_10pct',fraction<.10
    yield '10_to_15pct',(fraction>=.10)&(fraction<.15)
    yield 'at_least_15pct',fraction>=.15
    for x in run.base.SIZES:
        yield f'{x}m',sizes==x


def metrics(rows,sizes,mask):
    decision = model.evaluate(rows,mask,sizes)
    active = model.field(rows,'active')>0
    if (mask&~active).any():
        raise ValueError('release without response')
    # First index is the control. Use only matched triplets for paired successes.
    return dict(released=mask,abstained=active&~mask,absent=~active,
                retained=decision['retained'],paired=decision['paired'],within5=decision['within5'])


def contrast(data,sizes,trained):
    release = dict(model.screens(data,trained))
    ref = metrics(data,sizes,release['report'])
    ext = metrics(data,sizes,release['fusion'])
    # Frequency of discordant decisions, keeping false controls separate from shift gains.
    result = {}
    for key,a in ref.items():
        b = ext[key]
        result[key] = np.stack([a,b,b&~a,a&~b],axis=-1)
    return result


def block(batch,start,models,geom):
    n,m = batch.shape[:2]
    if n!=report.BLOCK or geom.shape!=(m,2):
        raise ValueError('check block or geometry shape')
    sizes = np.repeat([run.schedule(i)[1] for i in range(start,start+n)],m)
    data = batch.reshape(-1,*batch.shape[2:])
    selected = dict(groups(np.tile(geom[:,0],n),sizes))
    result = {}
    for h,trained in enumerate(models):
        for metric,counts in contrast(data[:,:,:,h,:],sizes,trained).items():
            for key,subset in selected.items():
                if subset.any():
                    result[h,metric,key] = (int(subset.sum()),counts[subset].sum(axis=0))
    return result


def summarize(blocks):
    if not blocks:
        raise ValueError('no results')
    for key in blocks[0]:
        h,metric,group = key
        denominator = blocks[0][key][0]
        if any(b[key][0]!=denominator for b in blocks):
            raise ValueError('unbalanced timing blocks')
        counts = np.stack([b[key][1] for b in blocks])
        arms = ('control','forward','backward')[-counts.shape[2]:]
        for i,case in enumerate(run.CASES):
            for j,arm in enumerate(arms):
                a,b,added,lost = counts[:,i,j,:].T
                change = 100.*(added-lost)/denominator
                if not np.array_equal(added-lost,b-a):
                    raise ValueError('discordance totals disagree')
                yield dict(horizon_s=h*3.5,case=case,group=group,metric=metric,arm=arm,
                           blocks=len(blocks),total=denominator*len(blocks),
                           report=int(a.sum()),fusion=int(b.sum()),
                           fusion_only=int(added.sum()),report_only=int(lost.sum()),
                           delta_pp=round(change.mean(),4),paired_se_pp=round(
                               change.std(ddof=1)/np.sqrt(len(blocks)),4) if len(blocks)>1 else '')


def compare(folder,cache,end,blind=False):
    run.verify(folder)
    start = run.BLIND_START if blind else run.CAL_END
    if end<=start or (end-start)%report.BLOCK or not blind and end>run.BLIND_START:
        raise ValueError('expected complete blocks within one split')
    geom = geometry(cache)
    models = report.calibrate(folder)
    blocks = [block(report.load(folder,i,i+report.BLOCK),i,models,geom)
              for i in range(start,end,report.BLOCK)]
    return list(summarize(blocks))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('cache',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--end',type=int,required=True)
    p.add_argument('--blind',action='store_true')
    a = p.parse_args()
    table = compare(a.folder,a.cache,a.end,a.blind)
    with a.output.open('x',newline='',encoding='utf8') as f:
        w = csv.DictWriter(f,fieldnames=list(table[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(table)
