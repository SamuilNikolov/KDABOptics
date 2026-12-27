"""Compare first-call clock guards on paired 1 Hz histories."""
import argparse
from pathlib import Path

from . import image_guard as model
from . import image_cache_results as scoring
from . import image_geometry_trials as repeat
from .receiver_results import save


def evaluate(root):
    models,spec = model.load_models()
    ds = repeat.data(root,name=repeat.GUARD)
    with repeat.registered(repeat.GUARD) as split:
        groups = list(model.band.sparse.report.masks(split))
    rows,pairs = [],[]
    for name in model.CHANNELS:
        data,tags = model.sample(ds,name)
        onset = scoring.first_displaced(data)
        values = model.assess(data,tags,models,spec)
        ref = values['original']
        for policy,out in values.items():
            keys = dict(channel=name,policy=policy)
            for group,mask in groups:
                if group not in ('all','A320neo','DA62') and name not in ('half','jump','reset','noisy_reset','extreme'):
                    continue
                extra = {}
                for side in ('forward','backward'):
                    original = ref[side]['supported']
                    retained = out[side]['supported']&original
                    extra[side+'_retained'] = int((retained&mask).sum())
                rows.append(dict(**keys,subset=group,**scoring.summarize(out,mask,onset),**extra))
            pairs.append(dict(**keys,**scoring.geometry.paired(out,ref)))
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
