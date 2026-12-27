"""Paired study of incomplete latency accounting and mixed timestamp provenance."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_proxy as model
from . import image_cache_results as scoring
from .receiver_results import save


def evaluate(root):
    spec = model.defense.validate(json.loads(model.defense.MODEL.read_text()))
    models = model.defense.band.load_models()
    repeat = model.defense.repeat
    ds = repeat.data(root,name=repeat.PROXY)
    with repeat.registered(repeat.PROXY) as split:
        groups = list(model.defense.band.sparse.report.masks(split))
    onset = scoring.first_displaced(ds)
    rows,pairs = [],[]
    clean = None
    for name in model.CHANNELS:
        raw,flag,caught = model.simulate(ds,name)
        for policy in model.POLICIES:
            suspect = caught if policy=='incomplete' else flag
            tags = model.filter_tags(raw,ds[3][:,1],policy,suspect=suspect)
            values = model.outcomes(ds,tags,models,spec)
            if policy=='trust':
                unfiltered = values
                if name=='clean':
                    clean = values
            for method,out in values.items():
                keys = dict(channel=name,filter=policy,screen=method)
                for group,mask in groups:
                    if group!='all' and (method!='learned' or name not in ('age10','age20','mix05','burst')):
                        continue
                    report_mask = np.repeat(mask,ds[1])
                    available = np.isfinite(tags)&report_mask
                    count = dict(reports=int(report_mask.sum()),present=int((np.isfinite(raw)&report_mask).sum()),
                                 retained_tags=int(available.sum()),affected=int((available&flag).sum()),
                                 future=int((available&(tags>ds[3][:,0])).sum()))
                    rows.append(dict(**keys,subset=group,**count,**scoring.summarize(out,mask,onset)))
                for ref,v in [('unfiltered',unfiltered),('clean',clean)]:
                    pairs.append(dict(**keys,ref=ref,**scoring.geometry.paired(out,v[method])))
        print(name,len(rows),flush=True)
    return rows,pairs


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',type=Path)
    a = p.parse_args()
    if a.out==a.pairs or a.out.exists() or a.pairs.exists():
        p.error('choose fresh paths')
    for path,rows in zip((a.out,a.pairs),evaluate(a.root),strict=True):
        save(path,rows)
