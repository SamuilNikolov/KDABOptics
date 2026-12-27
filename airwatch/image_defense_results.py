"""Held-out control comparisons of learned and statistical clock screens."""
import argparse
import json
from pathlib import Path

from . import image_defense as model
from . import image_cache_results as scoring
from .receiver_results import save

REFERENCE = ('fixed','padded600','default')


def evaluate_calls(calls,spec):
    def filter_calls(decisions):
        kept = []
        for arm,ok in zip(calls,decisions,strict=True):
            keep = arm['issued']&ok
            kept.append(dict(arm,issued=keep,verified=arm['verified']&keep))
        return model.band.sparse.report.outcomes(kept)
    fixed = [model.guard.margins(a['evidence'],0.) for a in calls]
    for method in ('original','padded600','padded900'):
        yield ('fixed',method,'default'),filter_calls(v[method]>0. for v in fixed)
    scores = [model.scores(a['x'],a['evidence'],spec['weights']) for a in calls]
    for panel in model.PANELS:
        for method in model.METHODS:
            for budget in model.BUDGETS:
                cut = spec['cuts'][panel][method][budget]
                yield (panel,method,budget),filter_calls(v[method]>cut for v in scores)


def evaluate(root,spec):
    models = model.band.load_models()
    ds = model.repeat.data(root,name=model.repeat.DEFENSE)
    with model.repeat.registered(model.repeat.DEFENSE) as split:
        groups = list(model.band.sparse.report.masks(split))
    rows,pairs = [],[]
    for name in model.guard.CHANNELS:
        calls = model.candidate(ds,name,models,model.SALT)
        data,_ = model.guard.sample(ds,name,salt=model.SALT)
        onset = scoring.first_displaced(data)
        values = dict(evaluate_calls(calls,spec))
        for (panel,method,budget),out in values.items():
            keys = dict(channel=name,cal=panel,method=method,budget=budget)
            for group,mask in groups:
                if group!='all' and name not in ('reset','half','noisy_reset'):
                    continue
                if group not in ('all','DA62','A320neo','10_25','25_45','45_65','65_120'):
                    continue
                rows.append(dict(**keys,subset=group,**scoring.summarize(out,mask,onset)))
            pairs.append(dict(**keys,**scoring.geometry.paired(out,values[REFERENCE])))
        print(name,len(rows),flush=True)
    return rows,pairs


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',type=Path)
    p.add_argument('--model',type=Path,default=model.MODEL)
    a = p.parse_args()
    if a.out==a.pairs or a.out.exists() or a.pairs.exists():
        p.error('choose fresh paths')
    spec = model.validate(json.loads(a.model.read_text()))
    for path,rows in zip((a.out,a.pairs),evaluate(a.root,spec),strict=True):
        save(path,rows)
