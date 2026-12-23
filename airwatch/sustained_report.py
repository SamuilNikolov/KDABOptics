"""Summarize first and subsequent optical errors without dropping late detections."""
import argparse
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from . import local_replay
from .dose_report import quantiles
from .persistent_support import POLICIES
from .recordings import read
from .reserve_protocol import digest, identifier, write_once
from .score import table
from .stress_noise import STRESS
from .sustained_campaign import design, validate
from .sustained_trial import GRID, prior


def classify(data,method):
    get = lambda k: np.asarray([a[method][k] for a in data])
    delay = get('first_s')
    hit = delay>=0.
    quiet = ~get('early') & ~hit[:,0]
    paired = quiet[:,None] & hit
    paired[:,[d in ('control','radial') for d,_ in GRID]] = False
    signed = paired & get('aligned')
    follow = signed & (get('follow_s')>=0.)
    supported = signed & get('peak_supported')
    before = get('instant_error')
    after = get('follow_error')
    fields = dict(raw=hit,paired=paired,signed=signed,by_2s=signed&(delay<=2.),
                  by_5s=signed&(delay<=5.),secondary=signed&~supported,
                  followed=follow,still_active=follow&get('still_active'),
                  improved=follow&(after<before),initial_5m=follow&(before<=5.),
                  follow_5m=follow&(after<=5.))
    fields['quiet'] = np.broadcast_to(quiet[:,None],hit.shape)
    return fields,get


def summarize(data,c,h):
    peak = classify(data,'peak')[0]['signed']
    for m in POLICIES:
        fields,get = classify(data,m)
        signed,follow = fields['signed'],fields['followed']
        fields.update(gained=signed&~peak,lost=peak&~signed)
        stats = {k:x.sum(axis=0).tolist() for k,x in fields.items()}
        for k in ('first_s','first_estimate','first_error','actual','instant_error'):
            quantiles(stats,k,np.where(signed,get(k),np.nan))
        for label,k in [('initial_matched','instant_error'),('follow_error','follow_error'),
                        ('follow_estimate','follow_estimate'),('follow_s','follow_s')]:
            quantiles(stats,label,np.where(follow,get(k),np.nan))
        for j,(d,x) in enumerate(GRID):
            yield dict(condition=c,delay_ms=h,method=m,direction=d,metres=x,windows=len(data),
                       **{k:v[j] for k,v in stats.items()})


def publish(root,folder,out):
    if out.exists():
        raise FileExistsError(out)
    plan,tasks,refs = design(root)
    if plan!=read(folder/'plan.json'):
        raise ValueError('different trial')
    keys = list(local_replay.task_keys(plan,tasks))
    local_replay.inventory(folder,keys,False)
    hashes = {}
    rows = []
    settings = list(product(prior.CONDITIONS,prior.DELAYS))+[(c,0) for c in STRESS]
    for c,h in settings:
        group = []
        for name,key in keys:
            s = key['spec']
            if (s['condition'],s['delay_ms'])!=(c,h):
                continue
            obj = read(folder/'jobs'/name)
            group.append(local_replay.verify(obj,key,lambda spec,r:validate(spec,r,refs)))
            hashes[name] = obj['hash']
        if len(group)!=320:
            raise ValueError('incomplete station inventory')
        rows.extend(summarize(group,c,h))
    if len(hashes)!=len(tasks):
        raise ValueError('missing study arm')
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,rows)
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
