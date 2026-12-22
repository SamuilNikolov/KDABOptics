"""Pixel equality and paired CPU timing on the verified UHD development video."""
import argparse
from hashlib import sha256
import json
import platform
from time import perf_counter_ns,thread_time_ns

import cv2
import numpy as np

from .capture_control import input_hashes
from .infer import search_image
from .recordings import read
from .score import table
from .uhd_trial import matched,plan
from .weather_data import ROOT


def pair(image,index):
    if image.shape!=(2160,3840,3) or image.dtype!=np.uint8:
        raise ValueError('expected a BGR UHD aperture')
    samples = {}
    buffers = {}
    for mode in (('exact','linear') if index%2 else ('linear','exact')):
        wall = perf_counter_ns()
        cpu = thread_time_ns()
        output = (search_image(image,1/3) if mode=='exact' else
                  cv2.resize(image,None,fx=1/3,fy=1/3,interpolation=cv2.INTER_LINEAR))
        cpu_elapsed = thread_time_ns()-cpu
        elapsed = perf_counter_ns()-wall
        buffers[mode] = output
        samples[mode+'_ms'] = elapsed/1e6
        samples[mode+'_thread_ms'] = cpu_elapsed/1e6
    if not np.array_equal(buffers['linear'],buffers['exact']):
        raise ValueError(f'pixel mismatch at {index}')
    return dict(frame=index,first='exact' if index%2 else 'linear',**samples),buffers['exact']


def summary(samples):
    if not samples or any(r['frame']!=i or r['first']!=('exact' if i%2 else 'linear')
                          for i,r in enumerate(samples)):
        raise ValueError('expected consecutive frames and alternating execution order')
    for first in ('all','linear','exact'):
        group = [r for r in samples if first=='all' or first==r['first']]
        for clock,key in [('wall','_ms'),('thread','_thread_ms')]:
            a,b = (np.array([r[m+key] for r in group]) for m in ('linear','exact'))
            if not len(group) or not np.isfinite([a,b]).all() or min(a.min(),b.min())<0:
                raise ValueError('missing or invalid duration')
            stats = {}
            for label,series in [('linear',a),('exact',b),('saved',a-b)]:
                for q in (50,95):
                    stats[f'{label}_ms{q}'] = round(float(np.percentile(series,q)),5)
            yield dict(first=first,clock=clock,frames=len(group),faster=int((a>b).sum()),**stats)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('source',help='verified four-scale replay directory')
    args = p.parse_args()
    folder = ROOT/args.name
    if not args.name.isidentifier() or not args.source.isidentifier() or folder.exists():
        p.error('provide local identifiers and a fresh destination')
    source = read(ROOT/args.source/'settings.json')
    _,_,_,control,trial = next(r for r in plan(source['first'],source['cap']) if r[0]==source['actor'])
    rec,_ = matched(control,trial)
    if source['inputs']!=input_hashes(rec.path):
        raise ValueError('unexpected video or timing data')
    cv2.setNumThreads(1)
    digest = sha256()
    samples = []
    for i,frame in rec.frames(single_decoder=True):
        image = rec.crop(frame)
        if i==0:
            for j in range(4):
                pair(image,j)
        row,reduced = pair(image,i)
        samples.append(row)
        digest.update(reduced)
        if (i+1)%90==0:
            print(i+1,'exact matches',flush=True)
    if len(samples)!=540:
        raise ValueError('incomplete aperture sequence')
    stats = list(summary(samples))
    meta = dict(source=args.source,inputs=source['inputs'],opencv=cv2.__version__,
                numpy=np.__version__,system=platform.system(),arch=platform.machine(),
                threads=cv2.getNumThreads(),reduced_bgr_sha256=digest.hexdigest())
    folder.mkdir(exist_ok=False)
    table(folder/'frames.csv',samples)
    table(folder/'summary.csv',stats)
    (folder/'settings.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
    print(stats[0])


if __name__=='__main__':
    main()
