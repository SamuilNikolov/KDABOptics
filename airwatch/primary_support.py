"""Temporal support for single-subject candidates. No identities or future frames."""
import argparse
from collections import deque
import csv
import json
from math import isfinite
from pathlib import Path
import sys

from .primary_score import evaluate,verify,LABELS


POLICIES = ('single','previous','either','both')


def geometry(box):
    x,y,r,b = box
    if not all(isfinite(v) for v in box) or r<=x or b<=y:
        raise ValueError('invalid box')
    return ((x+r)/2,(y+b)/2,r-x,b-y)


def compatible(here,prior,dt):
    x,y,w,h = here
    a,b,u,v = prior
    if not 0<dt<=.35 or max(w,u)>1.6*min(w,u) or max(h,v)>2.*min(h,v):
        return False
    # Allow translation during a pan, but reject sudden jumps in scale.
    return (abs(x-a)<=max(8.,(.35+3*dt)*min(w,u)) and
            abs(y-b)<=max(6.,(.5+4*dt)*min(h,v)))


class Support:
    def __init__(self,policy):
        if policy not in POLICIES:
            raise ValueError('unknown policy')
        self.policy = policy
        self.recent = deque(maxlen=2)

    def accept(self,t,box):
        if not isfinite(t) or (self.recent and t<=self.recent[-1][0]):
            raise ValueError('need increasing timestamps')
        here = geometry(box) if box is not None else None
        matches = [here is not None and old is not None and compatible(here,old,t-when)
                   for when,old in self.recent]
        # Save raw evidence. Saving only accepted boxes cannot start a track.
        self.recent.append((t,here))
        if here is None:
            return False
        if self.policy=='single':
            return True
        if self.policy=='previous':
            return bool(matches and matches[-1])
        return any(matches) if self.policy=='either' else sum(matches)==2


def filtered(rows,policy):
    support = Support(policy)
    for row in rows:
        detections = row['detections']
        if len(detections)>1:
            raise ValueError('only for single candidate input')
        box = detections[0]['box'] if detections else None
        keep = support.accept(row['pts_s'],box)
        yield dict(row,detections=detections if keep else [])


def study(folder):
    for clip in (*LABELS,'accra'):
        with (folder/f'{clip}-primary.jsonl').open(encoding='utf8') as source:
            rows = list(map(json.loads,source))
        stats = json.loads((folder/f'{clip}-primary-stats.json').read_bytes())
        verify(rows,stats)
        base = evaluate(clip,rows)
        for policy in POLICIES:
            selected = list(filtered(rows,policy))
            result = evaluate(clip,selected)
            yield dict(clip=clip,policy=policy,**result,lost=base['localized']-result['localized'],
                       sampled=len(selected),proposals=sum(bool(r['detections']) for r in selected))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    results = list(study(p.parse_args().folder))
    writer = csv.DictWriter(sys.stdout,fieldnames=list(results[0]),lineterminator='\n')
    writer.writeheader()
    writer.writerows(results)
