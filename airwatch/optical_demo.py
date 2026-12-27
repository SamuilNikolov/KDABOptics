"""Single-box image-only diagnostics. Join by exact frame and PTS, never clip identity."""
from math import isfinite

from .footage_score import iou


def combine(generic, motion, guarded):
    """Only attach a released type from a box overlapping the current proposal."""
    if len(generic)>1 or len(motion)>1:
        raise ValueError('single proposal per branch required')
    if generic and not .5<=generic[0]['score']<=1:
        raise ValueError('invalid generic detector score')
    proposal = generic or motion
    box = proposal[0]['box'] if proposal else None
    source = 'airplane' if generic else 'motion' if motion else 'none'
    if box is not None:
        iou(box,box)
    options = [(iou(box,r['box']),r['model']) for r in (guarded or [])
               if box is not None and r['model']]
    best = max((v for v,_ in options),default=None)
    types = {name for overlap,name in options if overlap>=.5}
    name = next(iter(types)) if len(types)==1 else None
    status = ('unavailable' if guarded is None else 'no proposal' if box is None else
              'conflict' if len(types)>1 else 'typed' if name else 'unresolved')
    return dict(source=source,box=box,score=generic[0]['score'] if generic else None,
                type_status=status,prediction=name,type_iou=best)


def paired(generic,motion,guarded=None):
    streams = [generic,motion]
    if guarded is not None:
        streams.append(guarded)
    last = -1.
    for i,rows in enumerate(zip(*streams,strict=True)):
        t = rows[0]['pts_s']
        if (not isfinite(t) or t<=last or
                any(row['frame']!=3*i or row['pts_s']!=t for row in rows)):
            raise ValueError('inconsistent video sample')
        last = t
        yield dict(frame=3*i,pts_s=t,**combine(rows[0]['detections'],rows[1]['detections'],
                   rows[2]['detections'] if guarded is not None else None))


def summarize(clip,rows,labels):
    """Evaluate only the independent sparse checks, count all releases separately."""
    from .footage_score import negative,score
    from collections import Counter
    predictions = [dict(frame=r['frame'],detections=[
        dict(box=r['box'],model=r['prediction'])] if r['box'] else []) for r in rows]
    typed = sum(bool(r['prediction']) for r in rows)
    if labels is None:
        result = negative(predictions)['negative']
        return dict(clip=clip,samples=len(rows),typed_proposals=None,targets=0,located=0,
                    typed_on_located=None,negatives=result['frames'],
                    negative_proposals=result['frames_with_rows'])
    counts = sum(score(predictions,labels).values(),Counter())
    matched = sum(bool(r['prediction']) and r['frame'] in labels
                  and iou(r['box'],labels[r['frame']][2])>=.5 for r in rows)
    return dict(clip=clip,samples=len(rows),typed_proposals=typed,targets=counts['frames'],
                located=counts['localized'],typed_on_located=matched,negatives=0,negative_proposals=0)


def diagnostic(folder,clip,network,stop):
    import cv2
    import json
    from hashlib import sha256
    from .coco_replay import Hybrid
    from .footage import timestamps
    from .primary_score import verify

    def read(mode):
        stats = json.loads((folder/f'{clip}-{mode}-stats.json').read_bytes())
        with (folder/f'{clip}-{mode}.jsonl').open(encoding='utf8') as f:
            rows = list(map(json.loads,f))
        return rows,verify(rows,stats),stats

    video = folder/f'{clip}.webm'
    motion,key,meta = read('supported')
    if ('prior frame support' not in meta['profile'] or sha256(video.read_bytes()).hexdigest()!=key[0]
            or key[2]!=timestamps(video)[::3].tolist()):
        raise ValueError('wrong motion history or source')
    guarded = None
    if clip!='accra':
        guarded,other,stats = read('auto')
        if other!=key or stats['profile']!='Guarded 811':
            raise ValueError('need matching Guarded replay')
    net = Hybrid(network)
    source = cv2.VideoCapture(str(video))
    try:
        generic = []
        for i in range(meta['frames']):
            if stop():
                raise InterruptedError('stop requested')
            if not source.grab():
                raise ValueError('incomplete source')
            if i%3==0:
                ok,pixels = source.retrieve()
                if not ok or list(pixels.shape[:2][::-1])!=key[1]:
                    raise ValueError('bad frame')
                generic.append(dict(frame=i,pts_s=key[2][i//3],detections=net.detect(pixels)))
        if source.grab():
            raise ValueError('extra frame')
    finally:
        source.release()
    return list(paired(generic,motion,guarded))


if __name__=='__main__':
    import argparse
    import csv
    import sys
    import time
    from pathlib import Path
    import cv2
    from .coco_air import CLIPS
    from .coco_cpu import CPU

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('model',type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    network = CPU(args.model,2)
    end = time.monotonic()+1800

    def stop():
        return time.monotonic()>=end or (args.folder/'STOP').exists()

    reports = [summarize(c,diagnostic(args.folder,c,network,stop),CLIPS[c])
               for c in ('pdx','delta','cve','levec','cbr','eko','accra')]
    writer = csv.DictWriter(sys.stdout,fieldnames=list(reports[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(reports)
