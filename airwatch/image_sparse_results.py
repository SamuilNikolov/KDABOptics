"""Score missing time tags on identical synthetic controls and shifts."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_sparse as model
from . import image_cache_results as scoring
from . import image_geometry_trials as repeat
from .receiver_results import save


def evaluate(root):
    spec = model.geometry.validate(json.loads(model.geometry.MODEL.read_text()))
    ds = repeat.data(root,name=repeat.SPARSE)
    onset = scoring.first_displaced(ds)
    with repeat.registered(repeat.SPARSE) as split:
        groups = list(model.report.masks(split))
    rows,pairs = [],[]
    for channel in model.SCENARIOS:
        tag = model.channel(ds,channel)
        for policy in model.POLICIES:
            values = model.predict(ds,tag,policy,spec)
            if policy=='adjacent':
                baseline = values
            for method,out in values.items():
                keys = dict(channel=channel,policy=policy,method=method)
                for group,mask in groups:
                    if group not in ('all','A320neo','DA62') and channel not in ('half','loss'):
                        continue
                    rows.append(dict(**keys,subset=group,**scoring.summarize(out,mask,onset)))
                pairs.append(dict(**keys,**scoring.geometry.paired(out,baseline[method])))
        print(channel,len(rows),int(np.isfinite(tag).sum()),len(tag),flush=True)
    return rows,pairs


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',type=Path)
    a = p.parse_args()
    if a.out==a.pairs or a.out.exists() or a.pairs.exists():
        p.error('use fresh paths')
    for path,rows in zip((a.out,a.pairs),evaluate(a.root),strict=True):
        save(path,rows)
