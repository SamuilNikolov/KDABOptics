"""Alternate detector input builders on the same crops, requiring exact float32 agreement."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from time import perf_counter_ns
from unittest.mock import patch

import cv2
import numpy as np

from . import infer
from .images import fill_batch,fill_grouped
from .recordings import read
from .score import table
from .uhd_joint import analyzer,validated_inputs
from .uhd_pipeline import replay
from .weather_data import ROOT


class Pair:
    def __init__(self):
        self.samples = []
        self.scratch = None

    def __call__(self,buf,planes,windows):
        if self.scratch is None:
            self.scratch = np.empty_like(buf)
        n = len(windows)
        order = len(self.samples)%2
        times = dict(batch=len(self.samples),size=n,first=('single','grouped')[order])
        calls = [('single',fill_batch,self.scratch),('grouped',fill_grouped,buf)]
        for name,fn,dest in (calls if not order else reversed(calls)):
            before = perf_counter_ns()
            fn(dest,planes,windows)
            times[name] = (perf_counter_ns()-before)/1e6
        if not np.array_equal(buf[:n],self.scratch[:n]):
            raise ValueError('changed detector inputs')
        self.samples.append(times)


def summary(samples):
    groups = defaultdict(list)
    for i,r in enumerate(samples):
        if (r['batch']!=i or r['first']!=('single','grouped')[i%2] or not 1<=r['size']<=8 or
                not all(np.isfinite(r[k]) and r[k]>0 for k in ('single','grouped'))):
            raise ValueError('invalid paired sample')
        for key in ('all',r['first']+'_first','size_'+str(r['size'])):
            groups[key].append(r)
    for name,group in groups.items():
        x,y = np.array([[r['single'],r['grouped']] for r in group]).T
        yield dict(group=name,batches=len(group),windows=sum(r['size'] for r in group),
                   faster=int((y<x).sum()),single_sum_ms=round(float(x.sum()),5),
                   grouped_sum_ms=round(float(y.sum()),5),saved_pct=round(float(100*(1-y.sum()/x.sum())),3),
                   single_p95=round(float(np.percentile(x,95)),5),grouped_p95=round(float(np.percentile(y,95)),5))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--reference',default='UHDPipeline811')
    a = p.parse_args()
    out = ROOT/a.name
    if not all(k.isidentifier() for k in vars(a).values()) or out.exists():
        p.error('use local identifiers and a fresh destination')
    prior = read(ROOT/a.reference/'settings.json')
    if not all(prior[k].isidentifier() for k in ('anchors','outlines')):
        raise ValueError('invalid reference names')
    rec,source,weights = validated_inputs(ROOT/prior['anchors'],ROOT/prior['outlines'])
    if any(prior[k]!=source[k] for k in ('inputs','weights')):
        raise ValueError('reference files changed')
    cv2.setNumThreads(1)
    net = infer.Network(weights[0],backend='cpu')
    engine = analyzer(rec,net,weights,'joint')
    pair = Pair()
    with patch.object(infer,'fill_batch',pair):
        results,_,_ = replay(rec,engine,False)
    digest = sha256(json.dumps(results,allow_nan=False,sort_keys=True).encode()).hexdigest()
    if digest!=prior['observations_sha256'] or not pair.samples:
        raise ValueError('observation change or no batches')
    stats = list(summary(pair.samples))
    out.mkdir(exist_ok=False)
    table(out/'summary.csv',stats)
    table(out/'batches.csv',pair.samples)
    meta = dict(**vars(a),observations_sha256=digest,opencv=cv2.__version__,frames=len(results),
                weights=source['weights'],inputs=source['inputs'])
    (out/'settings.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
    print(stats[0])


if __name__=='__main__':
    main()
