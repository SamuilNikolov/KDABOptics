"""Evaluate the same single-subject fallback only when generic detection abstains."""
import argparse
from collections import deque
import csv
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import time

import cv2
import numpy as np

from . import coco_replay as full
from .primary_support import compatible,geometry


class Deferred(full.Hybrid):
    def __init__(self,network):
        super().__init__(network)
        self.recent = deque(maxlen=3)
        self.saved = None
        self.evaluations = 0

    def proposal(self,frames):
        # A primary candidate uses only the current image and two motion references.
        # Prime the motion queue without computing unnecessary static proposals.
        engine = full.Primary()
        for t,im in frames[:-1]:
            engine.pan.step(dict(time_s=t),im)
        t,im = frames[-1]
        self.evaluations += 1
        result = engine.step(dict(time_s=t),im)
        return full.observation(result[0]) if result else None

    def step(self,frame,t):
        if not np.isfinite(t) or (self.recent and t<=self.recent[-1][0]):
            raise ValueError('need increasing timestamps')
        prior = list(self.recent)
        self.recent.append((t,frame))
        rows = self.detect(frame)
        if rows:
            self.saved = None
            return rows,True
        current = self.proposal(list(self.recent))
        if current is not None and prior and 0<t-prior[-1][0]<=.35:
            previous = self.saved[0] if self.saved is not None else self.proposal(prior)
            if previous and compatible(geometry(current['box']),geometry(previous['box']),t-prior[-1][0]):
                rows = [current]
        self.saved = (current,)
        return rows,False


def run(folder,name,network,stop):
    path = folder/f'{name}.webm'
    stats = json.loads((folder/f'{name}-primary-stats.json').read_bytes())
    if sha256(path.read_bytes()).hexdigest()!=stats['sha256']:
        raise ValueError('different video')
    pts = full.timestamps(path)
    if len(pts)!=stats['frames']:
        raise ValueError('incorrect number of frames')
    reader = cv2.VideoCapture(str(path))
    engine = Deferred(network)
    records = []
    begin = last = time.perf_counter()
    try:
        for i,t in enumerate(pts):
            if not reader.grab():
                raise ValueError('early end')
            if i%3:
                continue
            if stop():
                raise InterruptedError('requested stop')
            ok,image = reader.retrieve()
            if not ok or list(image.shape[:2][::-1])!=stats['dimensions']:
                raise ValueError('invalid image')
            rows,direct = engine.step(image,float(t))
            end = time.perf_counter()
            records.append(dict(frame=i,pts_s=t,detections=rows,direct=direct,elapsed=end-last))
            last = end
        if reader.grab():
            raise ValueError('extra frames')
    finally:
        reader.release()
    elapsed = time.perf_counter()-begin
    # Check every fallback opportunity after the replay. Generic hits are
    # compared against the earlier aggregate counts and sparse annotations.
    with (folder/f'{name}-supported.jsonl').open(encoding='utf8') as f:
        for live,old in zip(records,map(json.loads,f),strict=True):
            if (live['frame']!=old['frame'] or live['pts_s']!=old['pts_s'] or
                    (not live['direct'] and live['detections']!=old['detections'])):
                raise ValueError('fallback does not match on a used sample')
    t = np.array([r['pts_s'] for r in records])
    work = np.array([r['elapsed'] for r in records])
    lag = []
    backlog = 0.
    for dt,cost in zip(np.diff(t,prepend=t[0]),work,strict=True):
        backlog = max(0.,backlog-dt)+cost
        lag.append(backlog)
    labels = full.air.CLIPS[name]
    counts = full.air.score(records,labels) if labels else full.air.negative(records)
    return dict(clip=name,samples=len(records),direct=sum(r['direct'] for r in records),
                proposals=sum(len(r['detections']) for r in records),motion_calls=engine.evaluations,
                located=sum(s['localized'] for s in counts.values()),
                unmatched=sum(s['unmatched'] for s in counts.values()),elapsed_s=round(elapsed,3),
                mean_ms=round(work.mean()*1000,3),p95_ms=round(np.quantile(work,.95)*1000,3),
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
    network = full.CPU(a.model,2)
    rows = []
    for name in full.air.CLIPS:
        rows.append(run(a.folder,name,network,stop))
        print('Checked',name,flush=True)
    with a.output.open('x',encoding='utf8',newline='') as f:
        w = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
