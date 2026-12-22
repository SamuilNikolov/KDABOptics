"""Compare visual predictions from independently rendered Diamond paint controls."""
import argparse
import csv

import numpy as np

from .material_trials import setup,verify,COATS,AIRFRAMES,PASSES
from .recordings import Recording
from .score import table
from .weather_data import ROOT


def align(a,b,tolerance=1/60):
    """Mutual nearest visible scene times, with no repeated frame or label-based selection."""
    a,b = np.asarray(a),np.asarray(b)
    for t in (a,b):
        if t.ndim!=1 or not len(t) or not np.isfinite(t).all() or np.any(np.diff(t)<=0):
            raise ValueError('expected increasing scene times')
    def nearest(x,y):
        right = np.minimum(np.searchsorted(y,x),len(y)-1)
        left = np.maximum(right-1,0)
        return np.where(np.abs(x-y[left])<=np.abs(x-y[right]),left,right)
    j = nearest(a,b)
    i = np.flatnonzero((nearest(b,a)[j]==np.arange(len(a))) & (np.abs(a-b[j])<=tolerance))
    return i,j[i]


def compare(base,trial,actor):
    i,j = align(base[0],trial[0])
    if not len(i):
        raise ValueError('no aligned frames')
    a,b = base[1][i],trial[1][j]
    paired = (a!='') & (b!='')
    return dict(visible=len(trial[0]),found=int(trial[2].sum()),answered=int((trial[1]!='').sum()),
                correct=int((trial[1]==actor).sum()),matched=len(i),
                max_offset_ms=round(float(np.max(np.abs(base[0][i]-trial[0][j]))*1000),3),
                paired=int(paired.sum()),switches=int(((a!=b)&paired).sum()),
                acceptance_changes=int(((a!='')!=(b!='')).sum()),
                detection_changes=int((base[2][i]!=trial[2][j]).sum()),
                matched_stock_correct=int((a==actor).sum()),matched_correct=int((b==actor).sum()))


def evaluate(directory,take=1):
    with (directory/'frames.csv').open(encoding='utf8') as f:
        frames = {}
        for r in csv.DictReader(f):
            frames.setdefault(r['clip'],[]).append(r)
    with (directory/'summary.csv').open(encoding='utf8') as f:
        runs = list(csv.DictReader(f))
    if not runs or any(r['stride']!='1' or r['method']!='silhouette' for r in runs):
        raise ValueError('use full-rate silhouette replay')
    rows = []
    for actor in AIRFRAMES:
        for phase in PASSES:
            prefix = setup(actor,phase,'stock',take)[0].rsplit('_',1)[0]+'_'
            if not any(r['clip'].startswith(prefix) for r in runs):
                continue
            for coat in COATS:
                path = verify(setup(actor,phase,coat,take))
                key = path.parent.name+'_'+path.name
                data = frames[key]
                rec = Recording(path)
                series = (rec.scene[[int(r['frame']) for r in data]],
                          np.array([r['candidate'] if r['visual_identified']=='True' else '' for r in data]),
                          np.array([r['found']=='True' for r in data]))
                if coat=='stock':
                    base = series
                rows.append(dict(actor=actor,phase=phase,coat=coat,take=take,**compare(base,series,actor)))
    if len(rows)!=len(runs) or not rows:
        raise ValueError('expected complete matching sets')
    table(directory/'materials.csv',rows)
    return rows


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--take',type=int,default=1)
    a = p.parse_args()
    if not a.name.isidentifier():
        p.error('use the experiment identifier under Results/Recognition/weather')
    for row in evaluate(ROOT/a.name,a.take):
        print(row)
