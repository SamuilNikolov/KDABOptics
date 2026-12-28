"""Extract independent optical tracks from a pair of replay captures."""
import argparse
from collections import Counter
import json
from pathlib import Path

import cv2
import numpy as np

from .tower import Recognition

FIELDS = ('track','model','center_px','anchor_px','width_px','height_px','ray_enu')


def pixels(base, rows):
    with (base/'frames.mjpg').open('rb') as f:
        last=-1
        for slot,offset,n,_ in rows:
            if not last<slot<480 or offset!=f.tell() or n<=0:
                raise ValueError('invalid image index')
            last=slot
            buf=f.read(n)
            if len(buf)!=n or not buf.endswith(b'\xff\xd9'):
                raise ValueError('incomplete frame')
            im=cv2.imdecode(np.frombuffer(buf,np.uint8),1)
            if im is None or im.shape!=(720,1280,3):
                raise ValueError('bad frame')
            yield slot,im


def select(rows):
    counts=Counter(r['track'] for frame in rows if frame['slot']<210
                   for r in frame['detections'])
    if not counts:
        return None
    return counts.most_common(1)[0][0]


def extract(base,profile):
    meta=json.loads((base/'capture.json').read_text())
    rows=meta.pop('frames')
    rec=Recognition(profile)
    samples=[]
    for s,image in pixels(base,rows):
        detections=rec.step(dict(meta,time_s=s/30.,settled=True),image)
        if rec.epochs!=1:
            raise ValueError('track ID namespace changed')
        samples.append(dict(slot=s,cost_ms=rec.cost,
                            detections=[{k:r[k] for k in FIELDS} for r in detections]))
    key=select(samples)
    return dict(profile=rec.name,cameras=meta['cameras'],edge=meta['edge'],
                selected=key,samples=samples)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('base',type=Path)
    p.add_argument('--profile',choices=('auto','guarded','bundled'),default='auto')
    args=p.parse_args()
    cv2.setNumThreads(1)
    if not (args.base/'complete').is_file():
        raise ValueError('unfinished trial')
    for i in ('0','1'):
        base=args.base/i
        data=extract(base,args.profile)
        with (base/f'{args.profile}.json').open('x') as out:
            json.dump(data,out,allow_nan=False)
        print(i,data['profile'],data['selected'],Counter(
            (r['track'],r['model']) for s in data['samples'] for r in s['detections']
        ).most_common(10),flush=True)


if __name__=='__main__':
    main()
