"""Stress early and late timing correction when age and displacement change separately."""
import argparse
import csv
from datetime import datetime
from functools import partial
from pathlib import Path
import time

import numpy as np

from . import clock_precheck as early
from . import clock_witness as late
from . import coherence_run as run
from . import geometry_control as geometry

OFFSETS = (None,-3.,0.,3.)
FIRST_SEED = 7518000


def witness(seed,source,selected,truth,boundary,lag):
    values = late.clocks(seed,source,selected,truth,boundary,lag)['noise100']
    # Same state timestamp at repeated sightings of the same packet. Lose the
    # auxiliary timestamp, not the position, for a contiguous three seconds.
    gap = dict(values)
    for i,pair in selected.items():
        relative = source['pulse'][truth[i]]-boundary
        if -1.<=relative<2.:
            gap[pair] = np.nan
    return {'complete':values,'gap':gap}


def trial(seed,fraction,stop):
    scene = geometry.scene(seed,fraction)
    (case,start,source,events,truth), = run.base.schedules(scene,geometry.NAME,seed,('step',))
    selected,_,_,_ = run.base.dispatch(scene,events,'key_carry')
    for offset in OFFSETS:
        boundary = start+(offset or 0.)
        lag = .5 if offset is not None else 0.
        data = geometry.aged(source,boundary) if lag else source
        def replay(factory):
            if stop():
                raise InterruptedError('deadline or requested stop')
            return run.base.sample(scene,data,selected,truth,start,geometry.SHIFT,case,seed,
                                   geometry.NAME,factory=factory,audit=run.history)
        original = replay(run.base.Capture)
        for clock,readings in witness(seed,source,selected,truth,boundary,lag).items():
            key = (fraction,'none' if offset is None else offset,lag,clock)
            yield (*key,'late'),early.outcome(original,readings)
            for method in ('raw','median'):
                candidate = replay(partial(early.Precheck,method,readings))
                yield (*key,method),early.outcome(candidate)


def study(folder,count,until):
    if count<=0 or count%3:
        raise ValueError('need balanced offsets')
    def stop():
        return time.time()>=until or run.stopped(folder)
    groups = {}
    for i in range(count):
        for f in late.VIEWS:
            for key,row in trial(FIRST_SEED+i,f,stop):
                groups.setdefault(key,[]).append(row)
        if (i+1)%30==0:
            print('Completed timing draws',i+1,flush=True)
    rows = list(early.summary(groups,count))
    for row in rows:
        row['age_minus_shift_onset_s'] = row.pop('case')
    return rows


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--count',type=int,default=180)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=10800 or a.output.exists():
        p.error('fresh output and timezone-aware deadline within three hours required')
    data = study(a.folder,a.count,a.until.timestamp())
    with a.output.open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(data)
