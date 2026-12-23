"""Aggregate conditional slant and vertical signs. Preserve unsupported first responses."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import runway_camera as study,check_runway as check,local_replay
from .check_archive import read
from .pass_protocol import fingerprint_file
from .reserve_protocol import identifier,digest,write_once
from .score import table
from .step_report import quantiles


def score(row):
    a,b = row['first'],row['fixed']
    supported = bool(a and a['valid'])
    sign = bool(b and not b['low']<=0.<=b['high'])
    out = dict(stations=1,ready_packets=row['ready'],valid_packets=row['valid'],possible=row['possible'],
               raw=bool(a),supported=supported,prompt=supported and a['time']<=2.,
               wrong_sign=bool(a and (a['truth']>0. and a['high']<0. or a['truth']<0. and a['low']>0.)),
               fixed=bool(b),fixed_valid=bool(b and b['valid']),fixed_signed=sign,
               fixed_supported=sign and b['valid'])
    for k in ('optical','sensor','motion'):
        out[k+'_failed'] = bool(a and not a[k])
    values = {}
    if supported:
        values.update(time=a['time'],width=a['high']-a['low'],bound=max(a['low'],-a['high']))
    if b and b['valid']:
        values.update(fixed_width=b['high']-b['low'])
    return out,values


def summarize(entries):
    totals,stats = defaultdict(Counter),defaultdict(list)
    for spec,rows in entries:
        for (rule,c,w,k),x in zip(study.keys(),rows,strict=True):
            counts,values = score(x)
            scopes = ('all',*spec['clip'].rsplit('_',2)) if check.details(rule,c,w,k) else ('all',)
            for scope in scopes:
                key = scope,spec['profile'],rule,c,w,k
                totals[key].update(counts)
                for name,value in values.items():
                    stats[key,name].append(value)
    for key,x in sorted(totals.items()):
        s,p,r,c,w,k = key
        row = dict(scope=s,profile=p,rule=r,case=c,half_width_m=w,channel=k,**x)
        for name in ('time','bound','width','fixed_width'):
            quantiles(row,name,stats[key,name])
        yield row


def publish(root,out):
    source,folder = root/'Cadence836',root/'Runway911'
    plan,jobs = study.design(source)
    if (out.exists() or plan!=read(folder/'plan.json')
            or any(digest(source/(k+'.json'))!=v for k,v in plan['clips'].items())):
        raise ValueError('different camera track, design or existing output')
    hashes = []
    def entries():
        for s,r in local_replay.collect(folder,jobs,study.validate):
            hashes.append(identifier([s,r]))
            yield s,r
    data = list(summarize(entries()))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        file = dest/'summary.csv'
        table(file,data)
        file.write_bytes(file.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan,jobs=len(hashes),rows=identifier(hashes),
                   report=fingerprint_file(Path(__file__)),lf_tables={file.name:digest(file)}))
        print('Verified',check.audit(dest))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.root,a.publish)
