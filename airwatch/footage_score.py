"""Single-primary, sparse real-video diagnostics. Annotations never enter inference."""
import argparse
from collections import Counter
import json
from pathlib import Path

from math import isfinite

# Approximate visible extents, zero-based decoded frame indices, xyxy.
# See docs/FOOTAGE.md for creators, source hashes, attribution and limitations.
LEVEC = [
    (172,197,210,210),(191,215,231,227),(221,236,260,248),(275,270,314,282),
    (208,264,248,278),(301,206,337,219),(234,239,266,248),(317,208,345,216),
    (309,192,332,201),(286,145,308,152),(246,179,262,185)]
PDX = [
    (185,101,304,134),(174,96,309,135),(166,94,316,140),
    (151,89,334,141),(144,77,361,142),(109,65,384,146),
    (64,50,426,164),(47,26,480,196),(59,20,480,230),(21,37,480,238),
    (43,33,480,205),(84,52,442,178),(109,72,392,171),
    (116,85,352,170),(0,98,185,170)]
LABELS = {
    'levec':{1380+60*i:('small','C172P',box) for i,box in enumerate(LEVEC)},
    'pdx':{60+108*i:('sky' if i<7 else 'partial' if i<=10 or i==14 else 'rollout',
                     'A320neo',tuple(4*x for x in box)) for i,box in enumerate(PDX)}}
DELTA = {
    0:(188,97,275,118),1:(189,102,288,126),2:(211,103,321,130),
    3:(217,94,343,124),4:(208,85,356,122),5:(170,84,344,129),
    6:(144,93,356,147),7:(139,92,408,163),8:(110,60,469,161),
    13:(111,107,392,195),14:(69,121,305,190)}
LABELS['delta'] = {60+108*i:('approach' if i<9 else 'rollout','A330-300',
                              tuple(4*x for x in box)) for i,box in DELTA.items()}
TAXI = {
    'cve':[(96,122,291,167),(94,118,322,177),(73,104,348,191),
           (52,81,368,206),(60,100,461,199),(122,113,377,180),
           (169,118,327,166),(202,118,314,154),(222,122,304,152)],
    'eko':[(132,134,244,164),(123,133,255,166),(120,132,266,168),
           (120,132,290,171),(126,130,315,175),(120,128,340,183),
           (83,123,340,193),(54,104,350,202),(56,83,376,218),
           (0,98,448,209),(50,104,421,192),(121,113,370,178),
           (175,118,352,167),(195,124,325,165),(222,130,302,162)]}
for key,boxes in TAXI.items():
    LABELS[key] = {12+27*i:('taxi','C182',tuple(4*x for x in box))
                   for i,box in enumerate(boxes)}


def iou(a,b):
    def area(box):
        x,y,r,s = box
        if not all(map(isfinite,box)) or x>=r or y>=s:
            raise ValueError('bad box')
        return (r-x)*(s-y)
    common = max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    return common/(area(a)+area(b)-common)


def negative(records,frames=range(30,1100,90)):
    remaining = set(frames)
    stats = Counter()
    for row in records:
        index = row['frame']
        if index not in frames:
            continue
        if index not in remaining:
            raise ValueError('duplicate negative anchor')
        remaining.remove(index)
        stats['frames'] += 1
        stats['frames_with_rows'] += int(bool(row['detections']))
        stats['unmatched'] += len(row['detections'])
    if remaining:
        raise ValueError('missing negative anchors')
    return dict(negative=stats)


def score(records,labels,threshold=.5):
    if not 0<threshold<=1:
        raise ValueError('invalid overlap')
    remaining = set(labels)
    groups = {}
    for row in records:
        frame = row['frame']
        if frame not in labels:
            continue
        if frame not in remaining:
            raise ValueError('duplicate scored frame')
        remaining.remove(frame)
        group,target,box = labels[frame]
        stats = groups.setdefault(group,Counter())
        stats['frames'] += 1
        candidates = row['detections']
        hits = [iou(r['box'],box) for r in candidates]
        match = hits.index(max(hits)) if hits and max(hits)>=threshold else None
        stats['miss'] += int(match is None)
        for i,r in enumerate(candidates):
            label = r['model']
            if i==match:
                stats['localized'] += 1
                stats['untyped' if not label else 'correct' if label==target else 'wrong'] += 1
            else:
                stats['unmatched'] += 1
                stats['unmatched_typed'] += int(bool(label))
    if remaining:
        raise ValueError(f'missing anchor frames {sorted(remaining)}')
    return groups


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('clip',choices=[*LABELS,'accra'])
    p.add_argument('record',type=Path)
    p.add_argument('--iou',type=float,default=.5)
    a = p.parse_args()
    with a.record.open(encoding='utf8') as f:
        rows = map(json.loads,f)
        result = negative(rows) if a.clip=='accra' else score(rows,LABELS[a.clip],a.iou)
        print(json.dumps(result,sort_keys=True))
