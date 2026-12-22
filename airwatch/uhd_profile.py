"""CPU wall-time attribution for one verified joint UHD replay. Run in a dedicated process."""
import argparse
from collections import Counter
from contextlib import ExitStack,contextmanager
from functools import wraps
from hashlib import sha256
import json
from time import perf_counter_ns
from unittest.mock import patch

import cv2
import numpy as np

from . import infer,run
from .capture_control import input_hashes
from .recordings import evaluation_labels,read
from .score import table
from .source_delta import rows
from .uhd_joint import analyzer,arm_scores,validated_inputs
from .uhd_pipeline import replay,summarize
from .weather_data import ROOT


class Stages:
    """Nested calls debit the parent, so each measured interval belongs to one row."""
    def __init__(self,clock=perf_counter_ns):
        self.clock = clock
        self.frames = []
        self.stack = []

    def timed(self,name,fn):
        @wraps(fn)
        def wrapper(*args,**kwargs):
            if not self.stack:
                if name!='other':
                    raise ValueError('missing outer timer')
                self.frames.append((Counter(),Counter()))
            self.stack.append(0)
            start = self.clock()
            try:
                return fn(*args,**kwargs)
            finally:
                elapsed = self.clock()-start
                children = self.stack.pop()
                if self.stack:
                    self.stack[-1] += elapsed
                durations,counts = self.frames[-1]
                durations[name] += elapsed-children
                counts[name] += 1
        return wrapper

    @contextmanager
    def attach(self,engine,network):
        # Install wrappers once per process. No logging or per-frame mock call histories.
        shape = engine.shape
        entries = [(engine,'step','other'),(engine.search,'detect','detection_logic'),
                   (infer,'search_image','resize'),(engine.search.sweep,'update','motion'),
                   (engine.search.sweep,'peaks','peaks'),(infer,'fill_batch','patches'),
                   (network.net,'run','detector_onnx'),(run,'recover','recovery_logic'),
                   (run,'refine_anchors','anchor_logic'),(infer,'detail_patch','anchor_patches'),
                   (shape,'step','outline_logic'),(run,'describe','pose')]
        for branch in (shape.primary,shape.secondary):
            entries.extend([(branch,'segment','segmentation'),(branch,'classify','outline_head')])
        with ExitStack() as stack:
            for owner,key,name in entries:
                stack.enter_context(patch.object(owner,key,self.timed(name,getattr(owner,key))))
            yield


def report(samples,times):
    if not samples or len(samples)!=len(times):
        raise ValueError('incomplete profile')
    names = sorted({k for duration,_ in samples for k in duration})
    frames = []
    for i,((elapsed,calls),timing) in enumerate(zip(samples,times)):
        if (timing['frame']!=i or calls['other']!=1 or min(elapsed.values())<0 or
                not np.isfinite(timing['compute']) or sum(elapsed.values())>timing['compute']*1e6+1):
            raise ValueError('inconsistent frame timing')
        row = dict(frame=i,compute_ms=timing['compute'],decode_ms=timing['decode'])
        for name in names:
            row[name+'_ms'] = elapsed[name]/1e6
            row[name+'_calls'] = calls[name]
        frames.append(row)
    total = sum(r['compute_ms'] for r in frames)
    if total<=0:
        raise ValueError('expected positive compute time')
    stats = []
    for name in names:
        values = np.array([r[name+'_ms'] for r in frames])
        calls = np.array([r[name+'_calls'] for r in frames])
        stats.append(dict(stage=name,frames=len(frames),active=int((calls>0).sum()),calls=int(calls.sum()),
                          mean_ms=round(float(values.mean()),5),ms50=round(float(np.median(values)),5),
                          ms95=round(float(np.percentile(values,95)),5),
                          share_pct=round(float(values.sum()/total*100),3)))
    return sorted(stats,key=lambda r:-r['share_pct']),frames


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--reference',default='UHDPipeline811')
    a = p.parse_args()
    out = ROOT/a.name
    if not all(v.isidentifier() for v in vars(a).values()) or out.exists():
        p.error('use local identifiers and a fresh output')
    prior = read(ROOT/a.reference/'settings.json')
    if not all(prior[k].isidentifier() for k in ('anchors','outlines')):
        raise ValueError('invalid reference names')
    anchor,outline = ROOT/prior['anchors'],ROOT/prior['outlines']
    rec,source,weights = validated_inputs(anchor,outline)
    if (any(source[k]!=prior[k] for k in ('inputs','weights')) or prior['decoder_threads']!=2
            or prior['opencv_threads']!=1):
        raise ValueError('reference recipe differs')
    cv2.setNumThreads(1)
    net = infer.Network(weights[0],backend='cpu')
    engine = analyzer(rec,net,weights,'joint')
    stages = Stages()
    with stages.attach(engine,net):
        results,times,seconds = replay(rec,engine,False)
    digest = sha256(json.dumps(results,allow_nan=False,sort_keys=True).encode()).hexdigest()
    if digest!=prior['observations_sha256'] or input_hashes(rec.path)!=prior['inputs']:
        raise ValueError('profiled decisions or recording differ from reference')
    types = [r for r in rows(outline,'decisions.csv') if r['mode']=='grid']
    rays = [r for r in rows(anchor,'decisions.csv') if r['mode']=='detail']
    scores = arm_scores(rec,evaluation_labels(rec),results,types,rays)
    stats,frames = report(stages.frames,times)
    timing = summarize(times,seconds)
    meta = dict(**vars(a),observations_sha256=digest,opencv=cv2.__version__,backend=net.providers,
                inputs=source['inputs'],weights=source['weights'])
    out.mkdir(exist_ok=False)
    table(out/'stages.csv',stats)
    table(out/'frames.csv',frames)
    table(out/'summary.csv',[dict(**scores,**timing)])
    (out/'settings.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
    print(scores,timing)
    for r in stats[:5]:
        print(r)


if __name__=='__main__':
    main()
