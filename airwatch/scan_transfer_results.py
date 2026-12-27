"""Evaluate a previously frozen scan model without transfer retuning."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from .receiver_results import save
from .revision_trials import clips
from .scan_transfer_trials import CASES,FIRST,N,SIZES,OFFSETS,SIGNS,read,design
from .split_scan_model import LEVELS,first_pass,scores
from .split_scan_stream import MODEL,validate
from .split_scan_results import evaluate,summary
from .split_scan_trials import META


def subsets():
    names = np.tile(CASES,N*len(clips('test')))
    size,offset = np.repeat([design(i) for i in range(FIRST,FIRST+N)],
                            len(clips('test'))*len(CASES),axis=0).T
    yield 'all','all','all',np.ones(len(names),bool)
    for case in CASES:
        yield case,'all','all',names==case
        for m in SIZES:
            yield case,m,'all',(names==case)&(size==m)
        for dt in OFFSETS:
            yield case,'all',dt,(names==case)&(offset==dt)


def frozen():
    raw = MODEL.read_bytes().replace(b'\r\n',b'\n')
    if sha256(raw).hexdigest()!='95f399a4e488312fd3d847f492d94466aa005220f20673ad57c97fdd709d0307':
        raise ValueError('different calibration from original experiment')
    return validate(json.loads(raw))


def results(folder):
    spec = frozen()
    data,labels = [],[]
    for r in read(folder):
        for s in SIGNS:
            data.append(r['arms'][s])
            labels.append(s*r['size'])
    lengths = np.array([len(a) for a in data])
    truth = np.repeat(labels,lengths)
    a = np.concatenate(data)
    idx = first_pass(a[:,META.index('reference')],lengths,.5)
    records = {('reference',0.):evaluate(a,lengths,truth,idx,True)}
    cuts = {}
    for name,values in scores(a[:,len(META):],spec['weights']).items():
        for level,cut in zip(LEVELS,spec['cut'][name],strict=True):
            cuts[name,level] = cut
            idx = first_pass(values,lengths,cut)
            records[name,level] = evaluate(a,lengths,truth,idx)
    yield from summary(records,cuts,'transfer',layout=(N//12,subsets()))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,results(a.folder))
