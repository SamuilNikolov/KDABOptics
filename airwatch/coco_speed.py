"""Compare detector input precision and inference thread count on matched frames."""
import argparse
import csv
from datetime import datetime
from pathlib import Path
import time

import numpy as np

from . import coco_compare as compare
from . import coco_cpu as cpu
from . import coco_air as air


def packed(image):
    import cv2
    # The resize sees 8-bit data, so fractional pixel intensities are rounded.
    return cv2.dnn.blobFromImage(image,1./127.5,(320,320),(127.5,)*3,swapRB=True)


def change(before,after):
    if not before and not after:
        return 'empty'
    if not before:
        return 'extra'
    if not after:
        return 'lost'
    if air.iou(before[0]['box'],after[0]['box'])<.5:
        return 'moved'
    return 'kept'


def benchmark(folder,model,until):
    import cv2
    cv2.setNumThreads(1)
    sessions = {n:cpu.CPU(model,n) for n in (1,2)}
    modes = (('float',1),('packed',1),('float',2),('packed',2))
    times = {key:[] for key in modes}
    differences = {key:[] for key in modes}
    for _ in range(3):
        for session in sessions.values():
            session.detect(np.zeros((320,320,3),np.uint8))
    summary = []
    for name,labels in air.CLIPS.items():
        observed = {k:[] for k in modes}
        for i,image,_ in compare.frames(folder,name):
            if (time.time()>=until or (folder/'STOP').exists() or
                    (folder/'coherence'/'STOP').exists()):
                raise InterruptedError('requested stop')
            start = len(times[modes[0]])%4
            for key in modes[start:]+modes[:start]:
                method,threads = key
                t0 = time.perf_counter()
                pixels = packed(image) if method=='packed' else cpu.prepare(image,False)
                t1 = time.perf_counter()
                outputs = sessions[threads].run(pixels,image.shape[1],image.shape[0])
                t2 = time.perf_counter()
                times[key].append(((t1-t0)*1000,(t2-t0)*1000))
                selected = compare.choose(outputs,.5,[])
                observed[key].append(dict(frame=i,detections=selected))
            reference = observed[modes[0]][-1]['detections']
            for key,records in observed.items():
                differences[key].append(change(reference,records[-1]['detections']))
        for key,records in observed.items():
            counts = air.score(records,labels) if labels else air.negative(records)
            for group,r in counts.items():
                summary.append(dict(clip=name,group=group,method=key[0],threads=key[1],
                                    samples=r['frames'],located=r['localized'],missed=r['miss'],
                                    unmatched=r['unmatched']))
    performance = []
    for key,values in times.items():
        preparation,full = np.asarray(values).T
        performance.append(dict(method=key[0],threads=key[1],n=len(full),
                                prepare_ms=round(float(preparation.mean()),3),
                                mean_ms=round(float(full.mean()),3),
                                p50_ms=round(float(np.median(full)),3),
                                p95_ms=round(float(np.quantile(full,.95)),3),
                                **{k:differences[key].count(k)
                                   for k in ('extra','lost','moved','kept','empty')}))
    return summary,performance


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('model',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=10800:
        p.error('timezone-aware deadline within three hours required')
    paths = [a.output.with_suffix(ext) for ext in ('.csv','.timing.csv')]
    if any(p.exists() for p in paths):
        p.error('fresh output files required')
    for path,records in zip(paths,benchmark(a.folder,a.model,a.until.timestamp()),strict=True):
        with path.open('x',encoding='utf8',newline='') as f:
            writer = csv.DictWriter(f,fieldnames=list(records[0]),lineterminator='\n')
            writer.writeheader()
            writer.writerows(records)
