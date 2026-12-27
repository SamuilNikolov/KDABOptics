"""Experimental causal check on an existing type release using image proposals only."""
import argparse
from collections import Counter,deque
import json
import math
from pathlib import Path

from .footage_score import iou


class Support:
    """One-to-one overlap per frame. Only the current class may be retained."""
    def __init__(self,required=2,threshold=.5):
        if required not in (1,2,3) or not 0<threshold<=1:
            raise ValueError('invalid support rule')
        self.required = required
        self.threshold = threshold
        self.previous = deque(maxlen=2)
        self.last_time = None

    def step(self,rows,proposals):
        t = rows['pts_s']
        if (not math.isfinite(t) or t!=proposals['pts_s'] or rows['frame']!=proposals['frame']
                or self.last_time is not None and t<=self.last_time):
            raise ValueError('mismatched or unordered records')
        detections = rows['detections']
        boxes = proposals['detections']
        if len({d['track'] for d in detections})!=len(detections):
            raise ValueError('ambiguous track')
        if any(d['model'] for d in boxes):
            raise ValueError('expected untyped proposals')
        pairs = [(iou(d['box'],b['box']),i,j) for i,d in enumerate(detections)
                 for j,b in enumerate(boxes)]
        supported,used = set(),set()
        for overlap,i,j in sorted(pairs,key=lambda p:-p[0]):
            if overlap>=self.threshold and i not in supported and j not in used:
                supported.add(i)
                used.add(j)
        if self.last_time is not None and t-self.last_time>.45:
            self.previous.clear()
        self.last_time = t
        output = []
        current = set()
        for i,d in enumerate(detections):
            key = (d['track'],d['model'])
            if i in supported and d['model']:
                current.add(key)
            accept = key in current and 1+sum(key in old for old in self.previous)>=self.required
            output.append(dict(d,model=d['model'] if accept else None))
        self.previous.append(current)
        return dict(rows,detections=output)


def compare(records,proposals):
    gates = [Support(n) for n in (1,2,3)]
    counts = Counter()
    for row,candidate in zip(records,proposals,strict=True):
        counts['frames'] += 1
        counts['original'] += sum(bool(d['model']) for d in row['detections'])
        for gate in gates:
            result = gate.step(row,candidate)
            counts[f'support_{gate.required}'] += sum(bool(d['model']) for d in result['detections'])
    if not counts['frames']:
        raise ValueError('empty stream')
    return counts


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('tower',type=Path)
    p.add_argument('proposals',type=Path)
    a = p.parse_args()
    with a.tower.open(encoding='utf8') as src,a.proposals.open(encoding='utf8') as proposals:
        print(json.dumps(compare(map(json.loads,src),map(json.loads,proposals))))
