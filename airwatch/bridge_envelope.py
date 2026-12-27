"""Exploratory interval union after inspecting size transfer. No new fit."""
import argparse
import json
from pathlib import Path

from . import bridge_size as model
from . import bridge_size_results as results
from .receiver_results import save


def evaluate(root,spec,models):
    for transfer in (False,True):
        for panel,ds in results.panels(root,transfer):
            for policy,f in model.extract(ds,models):
                t = model.label(f,ds[0])
                status = results.flags(f,t)
                points,width = model.estimates(f,spec['fit'][policy])
                point = points['projected']
                lo,hi = model.envelope(f,point,width,spec['calibration'][policy])
                yield dict(panel=panel,policy=policy,method='projected',band='envelope',
                           **results.coverage(f,t,status,point,lo,hi))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    spec = model.validate(json.loads(model.MODEL.read_text()))
    save(a.out,evaluate(a.root,spec,model.detectors()))
