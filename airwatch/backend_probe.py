"""Check numeric detector portability on identical first-pass windows, before tracking."""
import argparse
from hashlib import sha256
import json
import platform

import cv2
import numpy as np

from .images import Sweep,fill_batch
from .infer import Network
from .material_trials import AIRFRAMES,PASSES,setup,verify
from .recordings import Recording
from .score import table
from .sensor_delta import validate_clock
from .weather_data import ROOT


def patches(rec):
    # Fixed development ticks. Do not use positions or truth to select detector patches.
    validate_clock(rec.scene,rec.serials)
    sweep = Sweep('rank')
    video = cv2.VideoCapture(str(rec.path/'Live.mp4'),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,1])
    try:
        for i in range(33):
            ok,frame = video.read()
            if not ok:
                raise IOError('missing exposure')
            view = sweep.update(rec.crop(frame),rec.scene[i])
            if i not in (16,24,32):
                continue
            points = sweep.peaks(view[1],limit=5,sensitive=True)
            params = [(*pt,w) for pt in points for w in (45,64,96,144,216,324)]
            if params:
                batch = np.empty((len(params),2,56,96),'f')
                fill_batch(batch,sweep.raw,params)
                yield i,batch,np.array([w for x,y,w in params])
    finally:
        video.release()


def compare(a,b,widths):
    if (a.shape!=b.shape or a.shape!=(len(widths),15) or not len(widths)
            or not np.isfinite(a).all() or not np.isfinite(b).all()
            or not np.isfinite(widths).all() or (widths<=0).any()):
        raise ValueError('invalid predictions or scales')
    def background(x):
        p = np.exp(x[:,:6]-x[:,:6].max(axis=1,keepdims=True))
        return p[:,0]/p.sum(axis=1)
    x,y = background(a),background(b)
    delta = np.abs(a.astype(float)-b)
    return dict(n=len(a),changed_rows=int(np.any(delta>0,axis=1).sum()),
                max_logit=float(delta[:,:6].max()),max_background=float(abs(x-y).max()),
                proposals=int((x<=.60).sum()),gate_changes=int(((x<=.60)!=(y<=.60)).sum()),
                max_center_px=float((np.linalg.norm(delta[:,6:8],axis=1)*widths/8).max()),
                max_anchor_px=float((np.linalg.norm(delta[:,8:10],axis=1)*widths/6).max()),
                max_orientation_deg=float((delta[:,12:]*[12.,6.,7.]).max()))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--model',default='Robust811')
    p.add_argument('--backend',choices=('opencv','coreml'),default='opencv')
    a = p.parse_args()
    if not a.name.isidentifier() or not a.model.isidentifier():
        p.error('use local names')
    cv2.setNumThreads(1)
    weights = ROOT/a.model/'detail.onnx'
    reference = Network(weights,'cpu')
    other = Network(weights,a.backend)
    trials = []
    for actor in AIRFRAMES:
        for phase in PASSES:
            rec = Recording(verify(setup(actor,phase,'blue',1,True,1920)))
            for i,batch,widths in patches(rec):
                digest = sha256(batch.tobytes()).hexdigest()
                base = reference(batch)
                alt = other(batch)
                if sha256(batch.tobytes()).hexdigest()!=digest:
                    raise ValueError('input changed')
                trials.append(dict(actor=actor,phase=phase,frame=i,digest=digest,
                                   **compare(base,alt,widths)))
    if not trials:
        raise ValueError('no search windows')
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    meta = dict(vars(a),platform=platform.system(),arch=platform.machine(),opencv=cv2.__version__,
                numpy=np.__version__,providers=other.providers,weights=sha256(weights.read_bytes()).hexdigest())
    (folder/'params.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
    table(folder/'windows.csv',trials)
    totals = {k:sum(r[k] for r in trials) for k in ('n','changed_rows','proposals','gate_changes')}
    print(totals,{k:max(r[k] for r in trials) for k in trials[0] if k.startswith('max_')})


if __name__=='__main__':
    main()
