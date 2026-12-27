"""Compare pixel precision and clock changes against a common synthetic baseline."""
import argparse
import json
from pathlib import Path

from . import image_bearing as optics
from . import image_cache_results as scoring
from . import image_epoch_results as report
from . import image_geometry as model
from . import image_geometry_results as geometry
from . import image_geometry_trials as repeat
from .receiver_results import save

CLOCKS = ('ms100','ms50','ms20','ideal')
VIEWS = ('recorded','centre','wideHD','wideUHD','narrowHD','narrowUHD')
METHODS = dict(strict='nominal',logistic='protected')


def evaluate(root,cache):
    spec = model.validate(json.loads(model.MODEL.read_text()))
    ds = repeat.data(root,name=repeat.LOCAL)
    onset = scoring.first_displaced(ds)
    with repeat.registered(repeat.LOCAL) as split:
        groups = list(report.masks(split))
    rows,paired,values = [],[],{}
    for lens,sample in optics.interventions(ds,optics.reference(cache)):
        if lens not in VIEWS:
            continue
        for clock in CLOCKS:
            arms = {name:[] for name in METHODS}
            for idx,_,screens,labels,y in model.batches(sample,clock,spec['weights']):
                for method,policy in METHODS.items():
                    cut = spec['cuts'][method][policy]
                    arms[method].append(report.first(len(ds[1]),idx,screens[method],
                                                     labels,y,method,cut,ds[3][:,0]))
            for method,items in arms.items():
                out = report.outcomes(items)
                values[lens,clock,method] = out
                for group,mask in groups:
                    if group not in ('all','A320neo','DA62','10_25','25_45','45_65','65_120'):
                        continue
                    rows.append(dict(lens=lens,clock=clock,method=method,subset=group,
                                     **scoring.summarize(out,mask,onset)))
        print(lens,len(rows),flush=True)
    for (lens,clock,method),out in values.items():
        controls = [('wideHD','ms100'),('wideHD','ms50'),(lens,'ms50')]
        for ref_lens,ref_clock in dict.fromkeys(controls):
            paired.append(dict(lens=lens,clock=clock,method=method,ref_lens=ref_lens,
                               ref_clock=ref_clock,**geometry.paired(out,values[ref_lens,ref_clock,method])))
    return rows,paired


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('cache',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',type=Path)
    a = p.parse_args()
    if a.out==a.pairs or a.out.exists() or a.pairs.exists():
        p.error('use fresh paths')
    for path,rows in zip((a.out,a.pairs),evaluate(a.root,a.cache),strict=True):
        save(path,rows)
