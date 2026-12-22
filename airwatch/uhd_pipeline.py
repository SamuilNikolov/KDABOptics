"""Measure saved-file decode through decision, preserving every frame and track."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
import platform
from time import perf_counter_ns

import cv2
import numpy as np

from .capture_control import input_hashes
from .infer import Network
from .recordings import evaluation_labels,prefetch_one,read
from .score import table
from .source_delta import rows
from .uhd_joint import analyzer,arm_scores,validated_inputs
from .weather_data import ROOT


def decoded(rec):
    with closing(rec.frames(decoder_threads=2)) as source:
        while True:
            start = perf_counter_ns()
            item = next(source,None)
            if item is None:
                return
            i,frame = item
            image = rec.crop(frame)
            yield i,image,start,perf_counter_ns()
            del item,frame,image


def replay(rec,engine,overlap):
    sequence = decoded(rec)
    observations,durations = [],[]
    start = previous = perf_counter_ns()
    with closing(prefetch_one(sequence) if overlap else sequence) as frames:
        for i,image,begin,ready in frames:
            if i!=len(durations):
                raise ValueError('unexpected frame sequence')
            t = rec.scene[i]
            consume = perf_counter_ns()
            values = engine.step({0:image},t)
            finish = perf_counter_ns()
            observations.append(dict(frame=i,t=t,observations=values))
            durations.append(dict(frame=i,decode=(ready-begin)/1e6,wait=(consume-ready)/1e6,
                                  compute=(finish-consume)/1e6,latency=(finish-begin)/1e6,
                                  interval=(finish-previous)/1e6))
            previous = finish
    seconds = (perf_counter_ns()-start)/1e9
    if len(durations)!=len(rec.scene):
        raise ValueError('incomplete recording')
    return observations,durations,seconds


def summarize(times,seconds):
    if not times or not np.isfinite(seconds) or seconds<=0:
        raise ValueError('invalid trial duration')
    data = np.array([[r[k] for k in ('decode','wait','compute','latency','interval')] for r in times])
    if (not np.isfinite(data).all() or (data<0).any() or data[:,4].sum()>seconds*1e3+1e-6 or
            not np.allclose(data[:,:3].sum(axis=1),data[:,3],rtol=0,atol=1e-6)):
        raise ValueError('invalid timing record')
    stats = dict(frames=len(times),seconds=round(seconds,5),fps=round(len(times)/seconds,3),
                 first_ms=round(float(data[0,4]),4),interval_over_budget=int((data[:,4]>1000/30).sum()))
    for key,col in zip(('decode','wait','compute','latency','interval'),data.T):
        for q in (50,95):
            stats[f'{key}_ms{q}'] = round(float(np.percentile(col,q)),4)
    return stats


def schedule(grouped_study):
    """Vary just one switch, with the faster decode path fixed for batch comparisons."""
    for flag in (False,True,True,False):
        yield (True,flag) if grouped_study else (flag,False)


def reference_digest(prior,source):
    if (any(prior[k]!=source[k] for k in ('inputs','weights')) or prior['decoder_threads']!=2
            or prior['opencv_threads']!=1 or prior['backend']!=['CPUExecutionProvider']):
        raise ValueError('incompatible pipeline reference')
    return prior['observations_sha256']


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--anchors',default='UHDAnchor811')
    p.add_argument('--outlines',default='UHDOutline811')
    p.add_argument('--grouped-vs',help='compare grouped preparation against this verified pipeline run')
    args = p.parse_args()
    out = ROOT/args.name
    if not all(v.isidentifier() for v in vars(args).values() if v is not None) or out.exists():
        p.error('use local experiment names and a new destination')
    anchor,outline = ROOT/args.anchors,ROOT/args.outlines
    rec,source,weights = validated_inputs(anchor,outline)
    cv2.setNumThreads(1)
    runs,frames = [],[]
    digest = None
    if args.grouped_vs:
        digest = reference_digest(read(ROOT/args.grouped_vs/'settings.json'),source)
    for order,(overlap,grouped) in enumerate(schedule(args.grouped_vs is not None),1):
        net = Network(weights[0],backend='cpu',grouped=grouped)
        engine = analyzer(rec,net,weights,'joint')
        results,times,seconds = replay(rec,engine,overlap)
        # Keep all labels, hashes and per-frame output outside both timed stages.
        signature = sha256(json.dumps(results,allow_nan=False,sort_keys=True).encode()).hexdigest()
        if digest is not None and digest!=signature:
            raise ValueError('observations changed across trials')
        digest = signature
        types = [r for r in rows(outline,'decisions.csv') if r['mode']=='grid']
        rays = [r for r in rows(anchor,'decisions.csv') if r['mode']=='detail']
        stats = arm_scores(rec,evaluation_labels(rec),results,types,rays)
        run = dict(order=order,prefetch=overlap,grouped=grouped)
        frames.extend(dict(**run,**r) for r in times)
        runs.append(dict(**run,**summarize(times,seconds),**stats))
        print(runs[-1],flush=True)
    if input_hashes(rec.path)!=source['inputs']:
        raise ValueError('recording changed during replay')
    meta = dict(**vars(args),inputs=source['inputs'],weights=source['weights'],backend=net.providers,
                opencv=cv2.__version__,system=platform.system(),architecture=platform.machine(),
                decoder_threads=2,opencv_threads=1,observations_sha256=digest)
    out.mkdir(exist_ok=False)
    table(out/'frames.csv',frames)
    table(out/'summary.csv',runs)
    (out/'settings.json').write_text(json.dumps(meta,indent=2),encoding='utf8')


if __name__=='__main__':
    main()
