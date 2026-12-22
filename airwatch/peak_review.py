"""Inspect rank proposals for slow background traffic on stock Full HD rain captures."""
import argparse
from collections import deque
from hashlib import sha256
import json

import cv2
import numpy as np

from .capture_control import control_weights,input_hashes
from .images import Sweep
from .infer import Network,classify_windows,decode
from .material_trials import verify,setup
from .recordings import Recording,evaluation_labels
from .score import table
from .sensor_delta import validate_clock
from .weather_data import ROOT

CASES = (('DA42','departure','C172P'),('DA62','departure','DA42'),
         ('DA62','landing','C172P'),('DA42','landing','DA62'))
MODES = ('rank','long_rank','long_both')


def changes(sequence,near,far):
    gray = sequence[-1]
    old = sequence[-1-far]
    raw = cv2.min(cv2.absdiff(gray,sequence[-1-near]),cv2.absdiff(gray,old))
    support = cv2.dilate(cv2.absdiff(sequence[-4],old),np.ones((3,5),'u1'))
    return raw,cv2.addWeighted(cv2.min(raw,support),.78,raw,.22,0)


def probes(sequence,net):
    # Uniform 30 Hz only. The rank control uses the exact 6, 17 and 3 frame lags.
    if len(sequence)!=37:
        raise ValueError('need 37 successive frames')
    raw,base = changes(sequence,6,17)
    long,slow = changes(sequence,18,36)
    for mode,energy,signal in zip(MODES,(base,slow,slow),(raw,raw,long)):
        points = Sweep.peaks(energy,limit=5,sensitive=True)
        params = [(*point,w) for point in points for w in (45,64,96,144,216,324)]
        boxes = []
        if params:
            outputs = classify_windows(net,(sequence[-1],signal),params)
            boxes = [b.center for b in decode(params,outputs) if b.prob.sum()>.65]
        yield mode,points,boxes


def scan(rec,net):
    validate_clock(rec.scene,rec.serials)
    if rec.fps!=30 or rec.windows!={0:(0,0,1920,1080)}:
        raise ValueError('expected a single Full HD aperture')
    history = deque(maxlen=37)
    results = []
    for i,image in rec.frames(single_decoder=True):
        history.append(cv2.cvtColor(rec.crop(image),cv2.COLOR_BGR2GRAY))
        if i>=36 and i%10==6:
            results.append((i,list(probes(history,net))))
    if [i for i,_ in results]!=list(range(36,540,10)):
        raise ValueError('incorrect sample clock')
    return results


def evaluate(results,truth):
    def nearest(points,i):
        return min((np.linalg.norm(p-truth['center'][i]) for p in points),default=np.inf)/truth['size'][i,0]
    for i,runs in results:
        if not truth['visible'][i]:
            continue
        for mode,peaks,boxes in runs:
            d,e = nearest(peaks,i),nearest(boxes,i)
            yield dict(frame=i,mode=mode,width=float(truth['size'][i,0]),peaks=len(peaks),boxes=len(boxes),
                       near=int(d<.25),strong=int(e<.25),near_only=int(d<.25 and e>=.25))


def summarize(records):
    result = []
    for mode in MODES:
        subset = [r for r in records if r['mode']==mode]
        if not subset:
            raise ValueError('missing probe results')
        result.append(dict(mode=mode,projected=len(subset),**{
            k:sum(r[k] for r in subset) for k in ('near','strong','near_only')}))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    a = p.parse_args()
    out = ROOT/a.name
    if not a.name.isidentifier() or out.exists():
        p.error('use a new local experiment name')
    cv2.setNumThreads(1)
    weights = control_weights()[0]
    net = Network(weights,backend='cpu')
    hashes = {}
    summary,all_rows = [],[]
    for actor,phase,other in CASES:
        path = verify(setup(actor,phase,'stock',1,True,1920))
        rec = Recording(path)
        hashes[path.parent.name] = input_hashes(path)
        results = scan(rec,net)
        for role,label in [('target',actor),('secondary',other)]:
            meta = dict(actor=actor,phase=phase,role=role,reference=label)
            data = list(evaluate(results,evaluation_labels(rec,actor=label)))
            all_rows.extend(dict(**meta,**r) for r in data)
            summary.extend(dict(**meta,**r) for r in summarize(data))
            print(actor,phase,label,[(s['projected'],s['near'],s['strong']) for s in summary[-3:]],flush=True)
    settings = dict(sha256=sha256(weights.read_bytes()).hexdigest(),inputs=hashes,opencv=cv2.__version__,
                    backend=net.providers)
    out.mkdir(exist_ok=False)
    table(out/'summary.csv',summary)
    table(out/'frames.csv',all_rows)
    (out/'settings.json').write_text(json.dumps(settings,indent=2),encoding='utf8')


if __name__=='__main__':
    main()
