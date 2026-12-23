"""Rebuild covariance-screen studies while retaining matched control and timing diagnostics."""
import argparse
from collections import Counter,defaultdict
from itertools import groupby,product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from . import adaptive_controls as controls,adaptive_trials as trials,local_replay
from .check_adaptive import audit,DETAIL,KEYS
from .dose_report import quantiles
from .pass_panels import labels
from .pass_report import geometry
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table


def exposure(entries):
    totals = defaultdict(Counter)
    for s,r in entries:
        for k,a in r['methods'].items():
            for actor in ('all',s['actor']):
                totals[s['profile'],actor,k].update(dict(circuits=1,packets=r['packets'],
                    paired=r['paired'],eligible=r['eligible'],affected=int(a['starts']>0),**a))
    for (p,actor,k),r in sorted(totals.items()):
        hours = r['packets']/18000
        yield dict(profile=p,scope=actor,method=k,**r,hours=round(hours,8),
                   starts_per_hour=round(r['starts']/hours,8),clusters_per_hour=round(r['clusters']/hours,8),
                   active_fraction=round(r['active']/r['paired'],10))


def pack(data):
    # Store a single family as dense arrays instead of keeping all job dictionaries live.
    groups = defaultdict(list)
    stations = []
    subsets = defaultdict(list)
    for s,r in data:
        for label in labels(s,r):
            subsets[label].append(len(stations))
        stations.append(geometry(s,r))
        for p,ms in product(trials.PROFILES_ALL,trials.DELAYS):
            row = r['profiles'][p][str(ms)]
            for k in trials.METHODS:
                a = row[k]
                groups[p,ms,k].append(np.array([a[name] for name in
                     ('time','error','aligned','split','required','width','nearest','lower_right','lower_up')]
                     +[[a['early']]*len(trials.CASES)],float))
    return stations,subsets,groups


def measures(group):
    t,e,aligned,split,req,width,nearest,h,v,early = np.stack(group,axis=1)
    signal = np.array([k not in ('control','radial') for k,x in trials.CASES])
    step = np.array([k!='ramp' for k,x in trials.CASES])
    raw = np.isfinite(t)
    added = np.isfinite(split)
    quiet = ~(early.astype(bool)|raw[:,:1])
    signed = raw & signal & quiet & aligned.astype(bool)
    prompt = signed & (t<=2.)
    accurate = prompt & (e<=5.)
    block = added & signed
    located = block & step
    out = dict(raw=raw,quiet=quiet,signed=signed,prompt=prompt,accurate=accurate,
               block=added,block_signed=block,block_accurate=accurate&added,located=located,
               exact=located&(split==0.),timing_possible=block&prompt&(req<=5.),
               timing_only=block&prompt&(req<=5.)&(e>5.))
    stats = {}
    for key,arr,support in [('time',t,signed),('error',e,signed),('split_error',abs(split),located),
                            ('block_error',e,block),('required',req,block),('width',width,block),
                            ('nearest',nearest,block),('lower_right',h,block),('lower_up',v,block)]:
        quantiles(stats,key,np.where(support,arr,np.nan))
    return out,stats


def panels(data,summary,subgroups):
    stations,subsets,groups = pack(data)
    family = stations[0]['family']
    for p,ms in product(trials.PROFILES_ALL,trials.DELAYS):
        for m in trials.METHODS:
            masks,stats = measures(groups.pop((p,ms,m)))
            if m=='angle60':
                base = masks
            for metric in ('raw','signed','accurate'):
                masks[metric+'_gained'] = masks[metric]&~base[metric]
                masks[metric+'_lost'] = base[metric]&~masks[metric]
            stats.update({k:x.sum(axis=0).tolist() for k,x in masks.items()})
            for i,(axis,size) in enumerate(trials.CASES):
                key = dict(family=family,profile=p,delay_ms=ms,method=m,axis=axis,size=size)
                summary.append(dict(key,stations=len(stations),**{k:x[i] for k,x in stats.items()}))
                if (axis,size) not in KEYS or p not in DETAIL or ms!=0:
                    continue
                for label,ix in sorted(subsets.items()):
                    subgroups.append(dict(key,scope=label,stations=len(ix),
                        **{k:int(v[ix,i].sum()) for k,v in masks.items()}))
    return stations


def publish(mode,folder,out):
    if mode=='controls':
        plan,tasks = controls.design()
        validate = controls.validate
    elif mode=='shifts':
        plan,tasks = trials.design(),list(trials.tasks())
        validate = trials.validate
    else:
        raise ValueError('unknown trial')
    if out.exists() or plan!=read(folder/'plan.json'):
        raise ValueError('different plan or existing archive')
    signatures = []
    def entries():
        for s,r in local_replay.collect(folder,tasks,validate):
            signatures.append(identifier([s,r]))
            yield s,r
    if mode=='controls':
        tables = dict(summary=list(exposure(entries())))
    else:
        tables = dict(stations=[],summary=[],subgroups=[])
        for _,part in groupby(entries(),key=lambda item:item[0]['family']):
            tables['stations'].extend(panels(part,tables['summary'],tables['subgroups']))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        files = {}
        for name,data in tables.items():
            path = dest/(name+'.csv')
            table(path,data)
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
            files[path.name] = digest(path)
        write_once(dest/'manifest.json',dict(plan=plan,rows=identifier(signatures),jobs=len(signatures),
                   report=digest(Path(__file__)),lf_tables=files))
        print('Verified',audit(mode,dest))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('controls','shifts'))
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.mode,a.folder,a.publish)
