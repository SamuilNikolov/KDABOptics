"""Bounded FFmpeg decode study. Verify all aperture pixels outside the timed runs."""
import argparse
from hashlib import sha256
import json
import platform
from time import perf_counter_ns

import cv2
import numpy as np

from .capture_control import input_hashes
from .infer import search_image
from .recordings import read
from .score import table
from .uhd_trial import matched,plan
from .weather_data import ROOT


THREADS = (1,2,4)


def images(rec,threads):
    count = 0
    for i,frame in rec.frames(decoder_threads=threads):
        if i!=count:
            raise ValueError('nonconsecutive video frames')
        image = rec.crop(frame)
        if image.shape!=(2160,3840,3) or image.dtype!=np.uint8:
            raise ValueError('expected a BGR UHD aperture')
        count += 1
        yield image
    if count!=540:
        raise ValueError('expected 540 decoded apertures')


def verify(rec,reduced):
    expected = None
    for threads in THREADS:
        full,small = sha256(),sha256()
        for image in images(rec,threads):
            full.update(np.ascontiguousarray(image))
            if threads==1:
                small.update(search_image(image,1/3))
        if threads==1 and small.hexdigest()!=reduced:
            raise ValueError('different normalized video from the pixel-center study')
        if expected is not None and expected!=full.hexdigest():
            raise ValueError('different native pixels across decoder configurations')
        expected = full.hexdigest()
        print('Verified',threads,expected[:12],flush=True)
    return expected


def measure(rec,threads):
    # Back-to-back reads. No hashes, neural networks, waits or logging in this interval.
    start = perf_counter_ns()
    ends = [perf_counter_ns() for _ in images(rec,threads)]
    closed = perf_counter_ns()
    return np.diff([start,*ends])/1e6,(closed-start)/1e9


def summary(duration,seconds):
    values = np.asarray(duration,float)
    if (values.shape!=(540,) or not np.isfinite(values).all() or np.any(values<=0) or
            not np.isfinite(seconds) or seconds<values.sum()/1000-1e-6):
        raise ValueError('invalid decode timeline')
    return dict(frames=len(values),first_ms=round(values[0],4),seconds=round(seconds,5),
                fps=round(len(values)/seconds,3),ms50=round(float(np.median(values)),4),
                ms95=round(float(np.percentile(values,95)),4),over_budget=int((values>1000/30).sum()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--reference',default='UHDDecimate811')
    a = p.parse_args()
    out = ROOT/a.name
    if not a.name.isidentifier() or not a.reference.isidentifier() or out.exists():
        p.error('use local experiment names and a new output')
    prior = read(ROOT/a.reference/'settings.json')
    if not prior['source'].isidentifier():
        raise ValueError('invalid source experiment')
    source = read(ROOT/prior['source']/'settings.json')
    _,_,_,control,trial = next(r for r in plan(source['first'],source['cap']) if r[0]==source['actor'])
    rec,_ = matched(control,trial)
    if not prior['inputs']==source['inputs']==input_hashes(rec.path):
        raise ValueError('changed source capture')
    cv2.setNumThreads(1)
    digest = verify(rec,prior['reduced_bgr_sha256'])
    stats,frames = [],[]
    for order,threads in enumerate(reversed(THREADS),1):
        values,elapsed = measure(rec,threads)
        stats.append(dict(order=order,threads=threads,**summary(values,elapsed)))
        frames.extend(dict(threads=threads,frame=i,ms=t) for i,t in enumerate(values))
        print(stats[-1],flush=True)
    if input_hashes(rec.path)!=prior['inputs']:
        raise ValueError('capture changed during benchmark')
    meta = dict(reference=a.reference,inputs=prior['inputs'],opencv=cv2.__version__,system=platform.system(),
                architecture=platform.machine(),native_sha256=digest,normalized_sha256=prior['reduced_bgr_sha256'])
    out.mkdir(exist_ok=False)
    table(out/'summary.csv',stats)
    table(out/'frames.csv',frames)
    (out/'settings.json').write_text(json.dumps(meta,indent=2),encoding='utf8')


if __name__=='__main__':
    main()
