"""Summarize all prospective Motion917 stations with paired success and loss counts."""
import argparse
from collections import Counter,defaultdict
from math import dist
from pathlib import Path
from tempfile import TemporaryDirectory

from . import local_replay,motion_transfer as sim
from .check_motion_transfer import BRANCHES,contrasts,audit,read
from .motion_protocol import require
from .pass_report import geometry
from .reserve_protocol import identifier,digest,write_once
from .score import table
from .step_report import quantiles


def score(r,quiet,early):
    branch = BRANCHES[r['branch']-1] if r else None
    status = {}
    for m in sim.METHODS:
        signed = prompt = accurate = False
        error = None
        if r and quiet:
            v,t = r['vectors'][m],r['target']
            signed = v[0]*t[0]+v[1]*t[1]>0.
            if signed:
                error = dist(v,t)
                prompt = r['time']<=2.
                accurate = prompt and error<=5.
        status[m] = dict(stations=1,early=early,quiet=quiet,raw=bool(r),clean_raw=bool(r) and quiet,
                         signed=signed,prompt=prompt,accurate=accurate,level_accurate=accurate and branch=='level',
                         **{k:k==branch for k in BRANCHES})
        status[m]['distance'] = error
    for m,counts in status.items():
        e = counts.pop('distance')
        for base in sim.METHODS[:-1]:
            a,b = counts['accurate'],status[base]['accurate']
            counts[base+'_gained'] = a and not b
            counts[base+'_lost'] = b and not a
        yield m,counts,e


def collect(entries,plan):
    station_rows,summary = [],[]
    totals = defaultdict(Counter)
    values = defaultdict(list)
    for spec,row in entries:
        station_rows.append(geometry(spec,row))
        for p,x in row['profiles'].items():
            for h,records in x['first'].items():
                quiet = not x['early'] and records[0] is None
                for (axis,size),r in zip(sim.CASES,records,strict=True):
                    for m,counts,error in score(r,quiet,x['early']):
                        key = spec['family'],p,int(h),axis,size,m
                        totals[key].update(counts)
                        if error is not None:
                            values[key,'error'].append(error)
                            values[key,'time'].append(r['time'])
    for key,counts in sorted(totals.items()):
        f,p,h,a,b,m = key
        out = dict(family=f,profile=p,delay_ms=h,axis=a,size=b,method=m,**counts)
        for field in ('error','time'):
            quantiles(out,field,values[key,field])
        summary.append(out)
    return dict(stations=station_rows,summary=summary,precision=list(contrasts(summary,plan)))


def publish(source,out):
    plan = require()
    if out.exists() or read(source/'plan.json')!=plan:
        raise ValueError('existing archive or different plan')
    signatures = []
    def entries():
        for spec,row in local_replay.collect(source,list(sim.tasks()),sim.validate):
            signatures.append(identifier([spec,row]))
            yield spec,row
    data = collect(entries(),plan)
    with TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)/'tables'
        folder.mkdir()
        files = {}
        for name,values in data.items():
            path = folder/(name+'.csv')
            table(path,values)
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
            files[path.name] = digest(path)
        write_once(folder/'manifest.json',dict(plan=plan,rows=identifier(signatures),jobs=len(signatures),
                                                lf_tables=files))
        print('Verified',audit(folder))
        folder.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    args = p.parse_args()
    publish(args.source,args.publish)
