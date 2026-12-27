"""Compare reported clocks and optical precision on identical local arrival histories."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import image_bearing as optics
from . import image_cache_results as scoring
from . import image_epoch_results as report
from . import image_geometry as tagged
from . import image_geometry_results as geometry
from . import image_local as local
from .receiver_results import save

CASES = ('original','pair','deep')
API = ('broad','hard','consensus')


def predictions(ds,network,spec,cal):
    decisions = {}
    def push(name,idx,screen,labels,y,cut=0.):
        result = report.first(len(ds[1]),idx,screen,labels,y,name,cut,ds[3][:,0])
        decisions.setdefault(name,[]).append(result)
    for idx,ok,x,labels,y in local.base.arms(ds):
        ready,z = local.context.window(ok,x)
        weights = network['weights']
        narrow = local.base.infer(x[ok],weights['frozen'])
        x5 = z[ready]
        hard = local.base.infer(x5,weights['hard'])
        joint = local.base.infer(x5,weights['joint'])
        blend = np.minimum(hard[0],joint[0]),.5*(hard[1]+joint[1])
        for name,pair in zip(API,(narrow,hard,blend),strict=True):
            eligible = ok if name=='broad' else ready
            verify = labels if name=='broad' else labels&local.base.lag(local.base.lag(labels))
            cut = local.cutoff(spec,name,'worst','strict')
            push(name,idx,local.base.select(eligible,*pair,cut),verify,y)
    for source in ('ms50','ideal','jump'):
        for idx,_,choices,labels,y in tagged.batches(ds,source,cal['weights']):
            for method,policy in [('strict','nominal'),('logistic','protected')]:
                if source=='ideal' and method!='strict':
                    continue
                push(source+'_'+method,idx,choices[method],labels,y,cal['cuts'][method][policy])
    return {key:report.outcomes(v) for key,v in decisions.items()}


def evaluate(root,cache):
    network = local.context.validate(json.loads(local.context.MODEL.read_text()))
    spec = local.validate(json.loads(local.MODEL.read_text()),network)
    cal = tagged.validate(json.loads(tagged.MODEL.read_text()))
    refs = optics.reference(cache)
    ds = local.repeat.data(root,name=local.repeat.LOCAL)
    with local.repeat.registered(local.repeat.LOCAL) as split:
        groups = list(report.masks(split))
    tables,pairs,baseline = [],[],{}
    for lens,changed in optics.interventions(ds,refs):
        for case in CASES:
            sample = local.cache.variant(changed,case,'local')
            onset = scoring.first_displaced(sample)
            values = predictions(sample,network,spec,cal)
            if lens in ('baseline','recorded','wideHD','narrowHD'):
                baseline[lens,case] = values
            for method,out in values.items():
                keys = dict(lens=lens,cache=case,method=method)
                for group,mask in groups:
                    if group not in ('all','A320neo','DA62') and (
                            case!='original' or method not in ('broad','ms50_strict')
                            or lens not in ('baseline','recorded','centre','wideHD','wideUHD')):
                        continue
                    tables.append(dict(**keys,subset=group,**scoring.summarize(out,mask,onset)))
                for label,ref in [('baseline','baseline'),('recorded','recorded'),
                                  ('HD',dict(wideUHD='wideHD',narrowUHD='narrowHD').get(lens))]:
                    if (ref,case) in baseline:
                        pairs.append(dict(**keys,reference=label,**geometry.paired(out,baseline[ref,case][method])))
            print(lens,case,len(tables),flush=True)
    return tables,pairs,optics.diagnostics(refs)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('cache',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('pairs',type=Path)
    p.add_argument('angles',type=Path)
    a = p.parse_args()
    paths = [a.out,a.pairs,a.angles]
    if len(set(paths))!=len(paths) or any(f.exists() for f in paths):
        p.error('use fresh paths')
    for path,rows in zip(paths,evaluate(a.root,a.cache),strict=True):
        save(path,rows)
