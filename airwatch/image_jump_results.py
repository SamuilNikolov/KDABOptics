"""Compare timing and optical screens during independent clock jumps on matched 1 Hz reports."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_jump as original
from . import image_broad as broad
from . import image_geometry_results as scoring
from .receiver_results import save

repeat = original.base.defense.repeat


def union_table(controls,spec,model=original):
    rows = []
    for m,values in controls.items():
        ref = controls['recalibrated']
        for suite,channels in [('trained',model.PROTECT),('all',model.CHANNELS)]:
            a = np.logical_or.reduce([values[c] for c in channels])
            b = np.logical_or.reduce([ref[c] for c in channels])
            delta = (a.astype(int)-b.astype(int)).reshape(10,-1).mean(1)*100.
            rows.append(dict(method=m,suite=suite,calibration=spec['cuts'][m]['count'],
                             n=len(a),false=int(a.sum()),added=int((a&~b).sum()),
                             lost=int((b&~a).sum()),pp=round(float(delta.mean()),5),
                             se=round(float(delta.std(ddof=1)/np.sqrt(10)),5)))
    return rows


def evaluate(root,spec,model=original):
    models = model.base.band.load_models()
    old = model.source_model()
    panel = repeat.BROAD if model is broad else repeat.JUMP
    details = ('mixed','clean','large','outside','return') if model is broad else ('mixed','mix05','degraded')
    ds = repeat.data(root,name=panel)
    with repeat.registered(panel) as split:
        groups = list(model.base.sparse.report.masks(split))
    rows,pairs,controls = [],[],{}
    for c in model.CHANNELS:
        tags,_,_,meta = model.fixture(ds,c,model.SALT)
        arms = model.decisions(ds,tags,spec,models,old)
        values = {m:model.base.sparse.report.outcomes(v) for m,v in arms.items()}
        for m,out in values.items():
            controls.setdefault(m,{})[c] = out['control']
            for group,mask in groups:
                if group!='all' and c not in details:
                    continue
                summary = model.base.sparse.report.summarize(out,mask)
                rows.append(dict(channel=c,method=m,subset=group,**summary))
            pairs.append(dict(channel=c,method=m,**meta,**scoring.paired(out,values['recalibrated'])))
        print(c,len(rows),flush=True)
    return rows,pairs,union_table(controls,spec,model)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',type=Path)
    p.add_argument('controls',type=Path)
    p.add_argument('--model',type=Path)
    p.add_argument('--broad',action='store_true',help='use the extended clock study')
    a = p.parse_args()
    targets = [v.resolve() for v in (a.out,a.pairs,a.controls)]
    if len(set(targets))!=3 or any(v.exists() for v in targets):
        p.error('choose three fresh paths')
    model = broad if a.broad else original
    spec = model.validate(json.loads((a.model or model.MODEL).read_text()))
    for path,rows in zip(targets,evaluate(a.root,spec,model),strict=True):
        save(path,rows)
