"""Export paired early, ongoing and onset estimates from the change comparison."""
import argparse
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from . import local_replay
from .dose_report import quantiles
from .dose_trial import CONDITIONS, DELAYS
from .joint_change import POLICIES
from .joint_sensitivity import GRID,design,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table
from .stress_noise import STRESS
from .sustained_report import classify


def summarize(data,c,h):
    peak = classify(data,'peak')[0]['signed']
    for method in POLICIES:
        fields,get = classify(data,method)
        signed,follow = fields['signed'],fields['followed']
        change = get('origin')>=0
        attached = signed & change
        fields.update(gained=signed&~peak,lost=peak&~signed,raw_change=change,
                      attached=attached,exact=attached&get('onset_exact'),
                      jump_5m=attached&(get('jump_error')<=5.),
                      optical_5m=attached&(get('optical_error')<=5.),
                      mean_5m=attached&(get('mean_onset_error')<=5.),
                      better=attached&(get('optical_error')<get('mean_onset_error')))
        stats = {k:v.sum(axis=0).tolist() for k,v in fields.items()}
        for k in ('first_s','first_estimate','first_error','actual','instant_error'):
            quantiles(stats,k,np.where(signed,get(k),np.nan))
        for label,k in [('initial_matched','instant_error'),('follow_error','follow_error'),
                        ('follow_estimate','follow_estimate'),('follow_s','follow_s')]:
            quantiles(stats,label,np.where(follow,get(k),np.nan))
        for k in ('onset_error','jump_error','optical_error','mean_onset_error'):
            quantiles(stats,k,np.where(attached,get(k),np.nan))
        for j,(d,x) in enumerate(GRID):
            yield dict(condition=c,delay_ms=h,method=method,direction=d,metres=x,
                       windows=len(data),**{k:v[j] for k,v in stats.items()})


def publish(root,folder,out):
    plan,tasks,refs = design(root)
    if out.exists() or plan!=read(folder/'plan.json'):
        raise ValueError('existing archive or changed protocol')
    keys = list(local_replay.task_keys(plan,tasks))
    local_replay.inventory(folder,keys,False)
    hashes = {}
    panels = []
    for c,h in list(product(CONDITIONS,DELAYS))+[(c,0) for c in STRESS]:
        group = []
        for name,key in keys:
            s = key['spec']
            if (s['condition'],s['delay_ms'])!=(c,h):
                continue
            obj = read(folder/'jobs'/name)
            group.append(local_replay.verify(obj,key,lambda spec,r:validate(spec,r,refs)))
            hashes[name] = obj['hash']
        if len(group)!=320:
            raise ValueError('missing sensitivity windows')
        panels.extend(summarize(group,c,h))
    if len(hashes)!=len(tasks):
        raise ValueError('missing receipts')
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,panels)
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan,results=identifier(hashes),
                   comparisons=len(tasks)*len(GRID)*len(POLICIES),report=digest(Path(__file__)),
                   lf_tables={path.name:digest(path)}))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.root,a.folder,a.publish)
