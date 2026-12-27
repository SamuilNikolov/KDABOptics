"""Time a complete sparse generic detector and motion fallback replay on local footage."""
import argparse
import csv
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import time

import cv2
import numpy as np

from . import coco_air as air
from .coco_compare import choose
from .coco_cpu import CPU
from .coco_speed import packed
from .footage import observation,timestamps
from .primary_proposal import Primary
from .primary_support import Support


class Hybrid:
    """Keep both histories current, including frames on which motion is not needed."""
    def __init__(self,network):
        self.net = network
        self.propose = Primary()
        self.support = Support('previous')

    def detect(self,frame):
        return choose(self.net.run(packed(frame),frame.shape[1],frame.shape[0]),.5,[])

    def fallback(self,frame,t):
        current = self.propose.step(dict(time_s=t),frame)
        box = observation(current[0]) if current else None
        if self.support.accept(t,box['box'] if box else None):
            return [box]
        return []


def replay(folder,name,network,stop):
    path = folder/f'{name}.webm'
    original = json.loads((folder/f'{name}-primary-stats.json').read_bytes())
    if sha256(path.read_bytes()).hexdigest()!=original['sha256']:
        raise ValueError('unexpected file digest')
    pts = timestamps(path)
    if len(pts)!=original['frames']:
        raise ValueError('inconsistent input frames')
    video = cv2.VideoCapture(str(path))
    engine = Hybrid(network)
    outputs = {'generic':[],'supported':[],'hybrid':[]}
    times = []
    start = last = time.perf_counter()
    try:
        for i,t in enumerate(pts):
            if not video.grab():
                raise ValueError('incomplete video')
            if i%3:
                continue
            if stop():
                raise InterruptedError('requested stop')
            ok,image = video.retrieve()
            if not ok or list(image.shape[:2][::-1])!=original['dimensions']:
                raise ValueError('invalid frame')
            ready = time.perf_counter()
            primary = engine.detect(image)
            mid = time.perf_counter()
            supported = engine.fallback(image,float(t))
            for key,boxes in zip(outputs,(primary,supported,primary or supported),strict=True):
                outputs[key].append(dict(frame=i,detections=boxes))
            end = time.perf_counter()
            times.append((t,ready-last,mid-ready,end-mid,end-last))
            last = end
        if video.grab():
            raise ValueError('extra frames')
    finally:
        video.release()
    elapsed = time.perf_counter()-start
    # Verify independent causal fallback history on every sample, before scoring.
    with (folder/f'{name}-supported.jsonl').open(encoding='utf8') as f:
        for live,stored in zip(outputs['supported'],map(json.loads,f),strict=True):
            if live['frame']!=stored['frame'] or live['detections']!=stored['detections']:
                raise ValueError('motion replay mismatch')
    t,decode,infer,motion,full = np.asarray(times).T
    # Simulate an ordered single consumer with no frame skipping beyond the
    # selected stride. Do not count this simulation as a live acquisition.
    backlog = 0.
    lag = []
    for dt,work in zip(np.diff(t,prepend=t[0]),full,strict=True):
        backlog = max(0.,backlog-dt)+work
        lag.append(backlog)
    labels = air.CLIPS[name]
    for mode,rows in outputs.items():
        counts = air.score(rows,labels) if labels else air.negative(rows)
        yield dict(clip=name,mode=mode,samples=len(times),proposals=sum(len(r['detections']) for r in rows),
                   anchors=sum(s['frames'] for s in counts.values()),
                   located=sum(s['localized'] for s in counts.values()),
                   missed=sum(s['miss'] for s in counts.values()),
                   unmatched=sum(s['unmatched'] for s in counts.values()),
                   elapsed_s=round(elapsed,3),decode_ms=round(decode.mean()*1000,3),
                   infer_ms=round(infer.mean()*1000,3),motion_ms=round(motion.mean()*1000,3),
                   average_ms=round(full.mean()*1000,3),p95_ms=round(np.quantile(full,.95)*1000,3),
                   simulated_p95_lag_ms=round(np.quantile(lag,.95)*1000,3),
                   simulated_over_250ms=int((np.array(lag)>.25).sum()))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('model',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=10800 or a.output.exists():
        p.error('fresh output and timezone-aware deadline within three hours required')
    def stop():
        return (time.time()>=a.until.timestamp() or (a.folder/'STOP').exists() or
                (a.folder/'coherence'/'STOP').exists())
    cv2.setNumThreads(1)
    net = CPU(a.model,2)
    data = []
    for clip in air.CLIPS:
        data.extend(replay(a.folder,clip,net,stop))
        print('Replayed',clip,flush=True)
    with a.output.open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(data)
