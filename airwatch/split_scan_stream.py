"""One opt-in two-boundary diagnostic per offline keyed receiver and camera episode."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

from .arrival import lines,seconds
from .epoch_shift import EpochStream
from .ray_path import PathMonitor
from .split_scan import FIELDS,candidates
from .split_scan_model import LEVELS,SCREENS,scores,train,calibrate
from .twin_stream import Dual,demo

MODEL = Path(__file__).resolve().parents[1]/'docs/metrics/pulse/split_scan.json'


def freeze(folder,path):
    weights = train(folder)
    cut = calibrate(folder,weights)
    spec = dict(version=1,fields=list(FIELDS),weights=weights,levels=list(LEVELS),
                cut={k:[cut[k,a] for a in LEVELS] for k in SCREENS})
    validate(spec)
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(spec,f,allow_nan=False,indent=2)
        f.write('\n')


def validate(spec):
    if spec['version']!=1 or spec['fields']!=list(FIELDS) or spec['levels']!=list(LEVELS):
        raise ValueError('different inference schema')
    for name,dim in (('kinematic',21),('camera',30),('hit',30)):
        w = spec['weights'][name]
        for key in ('coef','mean','sd'):
            a = np.asarray(w[key],float)
            if a.shape!=(dim,) or not np.isfinite(a).all() or (key=='sd' and (a<=0.).any()):
                raise ValueError('invalid model')
        if not np.isfinite(float(w['intercept'])):
            raise ValueError('invalid intercept')
    for key in SCREENS:
        a = np.asarray(spec['cut'][key],float)
        if a.shape!=(len(LEVELS),) or not np.isfinite(a).all() or (np.diff(a)>0.).any():
            raise ValueError('invalid cutoffs')
    return spec


def select(rows,spec,method,alpha):
    if not rows:
        return None
    # Preserve the precision used to archive and calibrate the candidates.
    x = np.array([[r[k] for k in FIELDS] for r in rows],dtype='<f4')
    values = scores(x,spec['weights'])[method]
    cut = spec['cut'][method][LEVELS.index(alpha)]
    passed = np.flatnonzero(values>cut)
    if not len(passed):
        return None
    i = int(passed[0])
    d = float(x[i,FIELDS.index('distance')])
    return dict(along_m=d,boundaries=2 if rows[i]['extra'] else 1,screen=method,
                score=float(values[i]),threshold=cut,control_target=alpha,
                pre=int(rows[i]['pre']),post=int(rows[i]['post']))


class Scan(PathMonitor):
    def __init__(self,spec,method,alpha):
        super().__init__()
        if method not in SCREENS or alpha not in LEVELS:
            raise ValueError('unsupported screen')
        self.spec,self.method,self.alpha = validate(spec),method,alpha

    def push(self,fix,camera,now):
        r = super().push(fix,camera,now)
        rows = candidates(self.buffer,self.rays)
        r['scan'] = select(rows,self.spec,self.method,self.alpha)
        return r


def replay(events,target,spec,method='both',alpha=.02):
    reader = EpochStream(target)
    reader.monitor = Scan(spec,method,alpha)
    adapter = Dual(target)
    for event in adapter.run(events):
        now = seconds(event['arrival_s'])
        while reader.pending:
            due = reader.pending[min(reader.pending)].due
            if due>=now:
                break
            for row in reader.run([dict(kind='tick',arrival_s=due)]):
                if row['scan']:
                    return dict(decision_s=row['decision_s'],emitted_s=now,**row['scan'])
        for row in reader.run([event]):
            if row['scan']:
                return dict(decision_s=row['decision_s'],emitted_s=now,**row['scan'])
    return None


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument('--demo',nargs=2,metavar=('CLIP','CASE'))
    source.add_argument('--events',type=Path)
    source.add_argument('--fit',type=Path,help='freeze calibration from a local scan archive')
    p.add_argument('--model',type=Path,default=MODEL)
    p.add_argument('--id')
    p.add_argument('--method',choices=SCREENS,default='both')
    p.add_argument('--alpha',type=float,choices=LEVELS,default=.02)
    a = p.parse_args()
    if a.fit:
        freeze(a.fit,a.model)
        sys.exit(0)
    if a.events and not a.id:
        p.error('--events requires --id')
    spec = json.loads(a.model.read_text(encoding='utf8'))
    if a.demo:
        result = replay(demo(*a.demo),'DEMO',spec,a.method,a.alpha)
    else:
        with a.events.open(encoding='utf-8-sig') as f:
            result = replay(lines(f),a.id,spec,a.method,a.alpha)
    print(json.dumps(dict(first_response=result),allow_nan=False))
