"""Require silhouette agreement before accepting a gradient family."""
import argparse
from collections import deque
import csv
from pathlib import Path

import cv2

from .gradient_replay import load_rows
from .pass_vote import silhouette_scores,winner
from .review_eval import TARGET,summary,write
from .transfer_check import heads


def shape_label(history,pair,box):
    """Short residual used by Sweep.short_planes, computed only for scored crops."""
    t,image = history[-1]
    if box is None or t-history[0][0]<.18:
        return ''
    past = min(history,key=lambda s:abs(t-s[0]-.185))[1]
    old = next((p for stamp,p in reversed(history) if t-stamp>.56),history[0][1])
    motion = cv2.min(cv2.absdiff(image,past),cv2.absdiff(image,old))
    label = winner(silhouette_scores(pair,(image,motion),box),False)
    return {'A320neo':'A320 family','B739':'737'}.get(label,'')


def evaluate(folder,checks):
    pair = heads()
    for name in TARGET:
        path,refs,rows = load_rows(folder,name)
        clip = {(int(c['frame']),c['mode']):c for c in checks if c['clip']==name}
        if len(clip)!=len(refs)*3:
            raise ValueError('missing checks')
        cap = cv2.VideoCapture(str(path))
        history = deque()
        try:
            for j,row in enumerate(rows):
                if (folder/'STOP').exists() or (folder/'coherence'/'STOP').exists():
                    raise InterruptedError('requested stop')
                if not all(cap.grab() for _ in range(3 if j else 1)):
                    raise ValueError('short recording')
                t = row['pts_s']-rows[0]['pts_s']
                if history and t-history[-1][0]>.45:
                    history.clear()
                ok,frame = cap.retrieve()
                if not ok:
                    raise ValueError('decode failure')
                history.append((t,cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)))
                while len(history)>3 and t-history[1][0]>1.2:
                    history.popleft()
                if row['frame'] not in refs:
                    continue
                shape = shape_label(history,pair,row['box'])
                for mode in ('single','recent','strict'):
                    check = clip[row['frame'],mode].copy()
                    if check['released']!=shape:
                        check['released'] = ''
                    yield check
        finally:
            cap.release()


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    for key in ('folder','cache','out'):
        p.add_argument(key,type=Path)
    args = p.parse_args()
    cv2.setNumThreads(1)
    args.out.mkdir(parents=True,exist_ok=False)
    with (args.cache/'checks.csv').open(encoding='utf8') as f:
        checks = list(csv.DictReader(f))
    data = list(evaluate(args.folder,checks))
    write(args.out/'checks.csv',data)
    write(args.out/'summary.csv',({k:v for k,v in r.items() if k!='median_ms'} for r in summary(data)))
