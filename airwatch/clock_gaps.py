"""Causal handling of missing second timestamps in synthetic matched replays."""
import argparse
import csv
from datetime import datetime
from functools import partial
import math
from pathlib import Path
import time

import numpy as np

from . import clock_offsets as stagger
from . import clock_precheck as early
from . import coherence_run as run
from . import geometry_control as geometry


class GapCheck(run.base.Capture):
    def __init__(self,method,readings):
        super().__init__()
        if method not in ('raw','hold','omit'):
            raise ValueError('unknown gap policy')
        self.gap_policy = method
        self.readings = readings
        self.correct = early.Correction('raw')
        self.saved = None

    def prepare(self,fix):
        stamp = self.readings[fix.t,fix.arrival]
        if self.correct.last is not None and fix.t<=self.correct.last:
            return fix
        if math.isfinite(stamp):
            self.saved = (fix.t,fix.t-stamp)
        elif self.gap_policy=='omit':
            self.correct.shift(fix.t,stamp)
            return None
        elif self.gap_policy=='hold':
            if self.saved is not None and fix.t-self.saved[0]<=3.5:
                stamp = fix.t-self.saved[1]
        return self.correct.apply(fix,stamp)

    def push(self,fix,camera,now):
        adjusted = self.prepare(fix)
        if adjusted is None:
            return {}
        return super().push(adjusted,camera,now)


def trial(seed,stop):
    scene = geometry.scene(seed,1.)
    for case,start,source,events,truth in run.base.schedules(scene,geometry.NAME,seed,geometry.CASES):
        selected,_,_,_ = run.base.dispatch(scene,events,'key_carry')
        for offset in stagger.OFFSETS:
            boundary = start+(offset or 0.)
            lag = .5 if offset is not None else 0.
            data = geometry.aged(source,boundary) if lag else source
            stamps = stagger.witness(seed,source,selected,truth,boundary,lag)['gap']
            for method in ('raw','hold','omit'):
                if stop():
                    raise InterruptedError('requested stop')
                group = (case,'none' if offset is None else offset,method)
                triplet = run.base.sample(scene,data,selected,truth,start,geometry.SHIFT,case,seed,
                    geometry.NAME,factory=partial(GapCheck,method,stamps),audit=run.history)
                events_by_arm = [triplet[k] for k in ('0','1','-1')]
                delays = [e['delay'] if e else np.nan for e in events_by_arm]
                yield group,np.column_stack((early.outcome(triplet),delays))


def study(folder,count,until):
    if count<6 or count%3:
        raise ValueError('need at least two balanced timing groups')
    def stop():
        return time.time()>=until or run.stopped(folder)
    groups = {}
    for i in range(count):
        for key,records in trial(stagger.FIRST_SEED+i,stop):
            groups.setdefault(key,[]).append(records)
        if (i+1)%30==0:
            print('Completed gap draws',i+1,flush=True)
    for (case,offset,method),records in groups.items():
        baseline = np.stack(groups[case,offset,'raw'])
        data = np.stack(records)
        for i,arm in enumerate(('control','forward','backward')):
            no_candidate,_,released,paired,within,delays = data[:,i].T
            column = 3 if i else 2
            a,b = data[:,i,column],baseline[:,i,column]
            delta = 100.*(a-b).reshape(-1,3).mean(axis=1)
            ok = delays[paired==1]
            yield dict(case=case,offset=offset,method=method,arm=arm,n=count,
                       candidates=count-int(no_candidate.sum()),released=int(released.sum()),
                       paired=int(paired.sum()) if i else '',within5=int(within.sum()) if i else '',
                       median_delay_s=round(float(np.median(ok)),4) if len(ok) else '',
                       added=int((a>b).sum()),lost=int((a<b).sum()),
                       delta_pp=round(delta.mean(),4),
                       paired_se_pp=round(delta.std(ddof=1)/np.sqrt(len(delta)),4))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--count',type=int,default=180)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=10800 or a.output.exists():
        p.error('fresh output and timezone-aware deadline within three hours required')
    data = list(study(a.folder,a.count,a.until.timestamp()))
    with a.output.open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(data)
