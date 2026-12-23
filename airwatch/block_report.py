"""Build paired development tables for block alarms, first estimates and losses."""
import argparse
from collections import Counter,defaultdict
from itertools import groupby,product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from . import block_controls as controls,block_trials as trials,local_replay
from .check_block import audit
from .dose_report import quantiles
from .pass_report import geometry
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table


def exposure(entries):
    groups = defaultdict(Counter)
    for s,r in entries:
        for m,v in r['methods'].items():
            for a in ('all',s['actor']):
                groups[s['profile'],a,m].update(dict(circuits=1,packets=r['packets'],
                    eligible=r['eligible'],affected=int(v['peaks']>0),**v))
    for (p,a,m),g in sorted(groups.items()):
        hours = g['packets']/18000
        yield dict(profile=p,scope=a,method=m,**g,hours=round(hours,8),
                   peaks_per_hour=round(g['peaks']/hours,8),
                   clusters_per_hour=round(g['clusters']/hours,8),
                   active_fraction=round(g['peaks']/g['eligible'],10))


def metrics(group,m):
    rows = [g[m] for g in group]
    t,e,split = (np.array([r[k] for r in rows],float) for k in ('time','error','split'))
    early = np.array([r['early'] for r in rows])[:,None]
    b = np.array([r['block'] for r in rows])
    signal = np.array([a not in ('control','radial') for a,_ in trials.CASES])
    step = np.array([a!='ramp' for a,_ in trials.CASES])
    raw = np.isfinite(t)
    quiet = np.broadcast_to(~(early|raw[:,:1]),raw.shape)
    signed = raw & quiet & signal & np.array([r['aligned'] for r in rows])
    accurate = signed & (e<=5.) & (t<=2.)
    estimate = b & signed & step
    measures = dict(quiet=quiet,raw=raw,signed=signed,prompt=signed & (t<=2.),accurate=accurate,
                    block=b,block_signed=b&signed,block_accurate=b&accurate,
                    located=estimate,exact=estimate & (split==0.))
    stats = {k:v.sum(axis=0).tolist() for k,v in measures.items()}
    for k,v,include in [('time',t,signed),('error',e,signed),('block_error',e,b&signed),
                        ('split_error',abs(split),estimate)]:
        quantiles(stats,k,np.where(include,v,np.nan))
    return stats,measures


def sensitivity(group):
    family = group[0][0]['family']
    for p,ms in product(trials.PROFILES,trials.DELAYS):
        data = [r['profiles'][p][str(ms)] for s,r in group]
        for m in trials.METHODS:
            stats,y = metrics(data,m)
            if m==trials.REFERENCE:
                ref = y
            for k in ('raw','signed','accurate'):
                stats[k+'_gained'] = (y[k]&~ref[k]).sum(axis=0).tolist()
                stats[k+'_lost'] = (ref[k]&~y[k]).sum(axis=0).tolist()
            for i,(axis,size) in enumerate(trials.CASES):
                yield dict(family=family,profile=p,delay_ms=ms,method=m,axis=axis,size=size,
                           stations=len(data),**{k:v[i] for k,v in stats.items()})


def publish(mode,folder,out):
    if mode=='controls':
        plan,tasks = controls.design()
        validate = controls.validate
    elif mode=='shifts':
        plan,tasks = trials.design(),list(trials.tasks())
        validate = trials.check
    else:
        raise ValueError('unknown study')
    if out.exists() or plan!=read(folder/'plan.json'):
        raise ValueError('changed inputs or existing archive')
    hashes = []
    def entries():
        for s,r in local_replay.collect(folder,tasks,validate):
            hashes.append(identifier([s,r]))
            yield s,r
    if mode=='controls':
        tables = dict(summary=list(exposure(entries())))
    else:
        tables = dict(summary=[],stations=[])
        for _,part in groupby(entries(),key=lambda x:x[0]['family']):
            group = list(part)
            tables['stations'].extend(geometry(s,r) for s,r in group)
            tables['summary'].extend(sensitivity(group))
            del group
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        files = {}
        for k,data in tables.items():
            path = dest/(k+'.csv')
            table(path,data)
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
            files[path.name] = digest(path)
        write_once(dest/'manifest.json',dict(plan=plan,rows=identifier(hashes),jobs=len(hashes),
                   lf_tables=files,report=digest(Path(__file__))))
        print('Verified',audit(mode,dest))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('controls','shifts'))
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.mode,a.folder,a.publish)
