"""Summarize changing noise conditions and preserve paired effects for both references."""
import argparse
from collections import Counter,defaultdict
from itertools import groupby,product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from . import scale_controls as controls,scale_trials as trials,local_replay
from .check_transition import audit,DETAIL,KEYS,BR,PAIRED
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
                    paired=r['paired'],affected=int(a['starts']>0),**a))
    for (p,actor,k),r in sorted(totals.items()):
        hours = r['packets']/18000
        yield dict(profile=p,scope=actor,method=k,**r,hours=round(hours,8),
                   starts_per_hour=round(r['starts']/hours,8),clusters_per_hour=round(r['clusters']/hours,8),
                   active_fraction=round(r['active']/r['paired'],10))


def masks(group):
    t,e,aligned,code,early = np.stack(group,axis=1)
    signal = np.array([k not in ('control','radial') for k,_ in trials.prior.CASES])
    raw = np.isfinite(t)
    quiet = ~(early.astype(bool)|raw[:,:1])
    signed = raw&quiet&signal&aligned.astype(bool)
    prompt = signed&(t<=2.)
    accurate = prompt&(e<=5.)
    out = dict(raw=raw,quiet=quiet,signed=signed,prompt=prompt,accurate=accurate)
    for i,src in enumerate(BR,1):
        out[src] = code==i
        out[src+'_accurate'] = accurate&(code==i)
    stats = {}
    for k,v in [('time',t),('error',e)]:
        quantiles(stats,k,np.where(signed,v,np.nan))
    return out,stats


def panels(data,summary,subgroups):
    groups = defaultdict(list)
    stations = []
    subsets = defaultdict(list)
    for s,r in data:
        for label in labels(s,r):
            subsets[label].append(len(stations))
        stations.append(geometry(s,r))
        for p,ms in product(trials.PROFILES,trials.prior.DELAYS):
            for k,a in r['profiles'][p][str(ms)].items():
                groups[p,ms,k].append(np.array([a[name] for name in
                     ('time','error','aligned','branch')]+[[a['early']]*len(trials.prior.CASES)],float))
    family = stations[0]['family']
    for p,ms in product(trials.PROFILES,trials.prior.DELAYS):
        references = {}
        for m in trials.METHODS:
            out,stats = masks(groups.pop((p,ms,m)))
            guard,addition = m.split('_')
            if guard=='original':
                references[addition] = {k:out[k] for k in PAIRED}
            for tag,ref in [('base',references['none']),('same',references[addition])]:
                for k in PAIRED:
                    out[k+'_'+tag+'_gained'] = out[k]&~ref[k]
                    out[k+'_'+tag+'_lost'] = ref[k]&~out[k]
            stats.update({k:x.sum(axis=0).tolist() for k,x in out.items()})
            for i,(axis,size) in enumerate(trials.prior.CASES):
                key = dict(family=family,profile=p,delay_ms=ms,method=m,axis=axis,size=size)
                summary.append(dict(key,stations=len(stations),**{k:x[i] for k,x in stats.items()}))
                if (axis,size) not in KEYS or p not in DETAIL or ms!=0:
                    continue
                for label,ix in sorted(subsets.items()):
                    subgroups.append(dict(key,scope=label,stations=len(ix),
                        **{k:int(v[ix,i].sum()) for k,v in out.items()}))
    return stations


def publish(mode,folder,out):
    if mode=='controls':
        plan,tasks = controls.design()
        validate = controls.validate
    elif mode=='shifts':
        plan,tasks = trials.design(),list(trials.prior.tasks())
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
