"""Compare source screening and source reliability shifts on matched 1 Hz reports."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_quality as model
from . import image_geometry_results as scoring
from .receiver_results import save

repeat = model.defense.repeat


def union_table(controls,spec):
    rows = []
    for (level,cal,m),values in controls.items():
        ref = controls['blind','blind',m]
        for suite,channels in [('trained',model.PROTECT),('all',model.CHANNELS)]:
            a = np.logical_or.reduce([values[c] for c in channels])
            b = np.logical_or.reduce([ref[c] for c in channels])
            delta = (a.astype(int)-b.astype(int)).reshape(10,-1).mean(1)*100.
            rows.append(dict(level=level,cal=cal,method=m,suite=suite,
                             calibration=spec['cuts'][cal][m]['count'],
                             n=len(a),false=int(a.sum()),added=int((a&~b).sum()),
                             lost=int((b&~a).sum()),pp=round(float(delta.mean()),5),
                             se=round(float(delta.std(ddof=1)/np.sqrt(10)),5)))
    return rows


def evaluate(root,spec):
    models = model.band.load_models()
    ds = repeat.data(root,name=repeat.QUALITY)
    with repeat.registered(repeat.QUALITY) as split:
        groups = list(model.sparse.report.masks(split))
    rows,pairs,controls = [],[],{}
    for c in model.CHANNELS:
        fixture = model.simulate(ds,c,model.SALT)
        reference = {}
        for level in model.SENSITIVITY:
            tags,_,meta = model.filter_source(*fixture,level)
            levels = [level] if level=='s99' else [level,'s99']
            for (cal,m),arms in model.decisions(ds,tags,spec,models,levels).items():
                out = model.sparse.report.outcomes(arms)
                controls.setdefault((level,cal,m),{})[c] = out['control']
                if cal==level=='blind':
                    reference[m] = out
                keys = dict(channel=c,level=level,cal=cal,method=m)
                for group,mask in groups:
                    if group!='all' and (c!='mix05' or cal!=level):
                        continue
                    rows.append(dict(**keys,subset=group,**model.sparse.report.summarize(out,mask)))
                pairs.append(dict(**keys,**meta,**scoring.paired(out,reference[m])))
            print(c,level,len(rows),flush=True)
    return rows,pairs,union_table(controls,spec)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',type=Path)
    p.add_argument('controls',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    targets = [v.resolve() for v in (a.out,a.pairs,a.controls)]
    if len(set(targets))!=3 or any(v.exists() for v in targets):
        p.error('choose three fresh paths')
    spec = model.validate(json.loads(a.model.read_text()))
    for path,rows in zip(targets,evaluate(a.root,spec),strict=True):
        save(path,rows)
