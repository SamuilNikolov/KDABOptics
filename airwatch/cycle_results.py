"""Challenge camera timing inferences with recurrent excursions."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import cycle_trials as cycle
from . import return_pair
from . import return_trials as first
from .rebound_results import evaluate
from .rebound_trials import META
from .receiver_results import save
from .return_model import MODEL,validate
from .return_results import summary
from .split_scan_model import first_pass


def rules(bank,cuts):
    """Emit signed distances on this release only. Calibration stays frozen."""
    camera,mixed = bank['camera']
    margin,plain = bank['union']
    contrast,_ = bank['learned']
    image = camera>cuts['camera']
    physical = margin>cuts['margin']
    learned = contrast>cuts['contrast']
    coherent = (mixed*plain>0.) & np.isfinite(margin)
    guarded = return_pair.guarded(bank,cuts)
    return dict(camera=(image,mixed),margin=(physical,plain),contrast=(learned,plain),
                guard=(guarded,mixed),strict=(image & coherent & (margin>1.),mixed),
                both=(image & coherent & learned,mixed),
                rescue=(physical | guarded,np.where(guarded,mixed,plain)),
                conditional=(guarded | learned,np.where(guarded,mixed,plain)))


def measure(meta,x,ns,truth):
    spec = validate(json.loads(MODEL.read_text()))
    base = return_pair.previous()
    bank = return_pair.branches(x,spec['weights'],base)
    cuts = dict(camera=base['cuts']['camera']['wide'],margin=spec['cuts']['margin'],
                contrast=spec['cuts']['contrast'])
    idx = first_pass(meta[:,META.index('reference')],ns,.5)
    records = dict(reference=evaluate(meta,ns,truth,idx,meta[:,META.index('ref_distance')]))
    for key,(keep,d) in rules(bank,cuts).items():
        idx = first_pass(keep,ns,.5)
        records[key] = evaluate(meta,ns,truth,idx,d)
    return records,{k:cuts.get(k,'') for k in records}


def results(folder,study):
    records,cuts = measure(*study.data(folder))
    yield from summary(records,cuts,True,study,('reference','camera','contrast','margin'))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    a.out.mkdir(exist_ok=True,parents=True)
    save(a.out/'discovery.csv',results(a.root/'Return',first))
    save(a.out/'cycle.csv',results(a.root/'Cycle',cycle))
