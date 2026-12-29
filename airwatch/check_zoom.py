"""Validate matched digital-zoom aggregates without the local camera recordings."""
import csv
from math import isfinite

from .check_weather_grid import ROOT
from .digital_zoom import SHOTS,SKIES
from .zoom_summary import MODES,PHASES


def table(path):
    data={}
    with path.open(newline='') as f:
        for raw in csv.DictReader(f,strict=True):
            key=tuple(raw.pop(k) for k in ('grouping','value','mode'))
            if key in data or None in raw or None in raw.values():
                raise ValueError('duplicate or malformed summary')
            row={}
            for k,v in raw.items():
                x=(float(v) if v else None) if '_mae_' in k or k.endswith('_ms') else int(v)
                if x is not None and (not isfinite(x) or x<0):
                    raise ValueError('invalid measurement')
                row[k]=x
            data[key]=row
    return data


def reconcile(data,groups):
    for m in MODES:
        total=data['all','all',m]
        for key,values in groups:
            parts=[data[key,v,m] for v in values]
            for k,x in total.items():
                if k.endswith('_ms'):
                    continue
                if '_mae_' in k:
                    prefix=k.split('_')[0]
                    n={'own':('positions' if 'positions' in total else 'usable'),
                       'paired':'paired','baseline':'paired','shared':'shared'}[prefix]
                    if total[n]:
                        avg=sum((r[k] or 0.)*r[n] for r in parts)/total[n]
                        if abs(avg-x)>1.1e-6:
                            raise ValueError('inconsistent weighted error')
                elif sum(r[k] for r in parts)!=x:
                    raise ValueError('inconsistent totals')


def check(root=ROOT):
    poses,trials,costs=[table(root/('zoom_'+name+'.csv')) for name in ('optical','radio','service')]
    if list(map(len,(poses,trials,costs)))!=[56,36,36]:
        raise ValueError('bad design')
    for (g,v,m),r in poses.items():
        base=poses[g,v,'trim']
        if (not r['shared']==base['shared']<=r['paired']<=r['positions']
                or r['positions']+r['missing']+r['unsupported']!=r['scheduled']
                or r['positions']-r['gained']!=r['paired'] or base['positions']-r['lost']!=r['paired']):
            raise ValueError('mismatched positions')
        for p,n in [('own','positions'),('shared','shared'),('paired','paired'),('baseline','paired')]:
            if (r[p+'_correct']+r[p+'_wrong']>r[n] or
                    any((x is None)!=(r[n]==0) for k,x in r.items() if k.startswith(p+'_mae_'))):
                raise ValueError('wrong optical denominators')
        if g=='phase':
            continue
        f=costs[g,v,m]
        n=f['recordings']
        if (r['scheduled']!=n*131 or f['scheduled']!=480*n or
                sum(f[k] for k in ('ready','unregistered','no_image'))!=f['scheduled']
                or f['no_image']!=costs[g,v,'trim']['no_image']
                or f['over_30hz']>f['measured'] or m!='blind' and f['unregistered']
                or f['measured']!=(0 if m=='trim' else f['ready'])
                or any((f[k] is None)!=(f['measured']==0) for k in ('p50_b_ms','p95_b_ms'))
                or f['measured'] and f['p50_b_ms']>f['p95_b_ms']):
            raise ValueError('wrong exposure or processing totals')
        v0=trials[g,v,'trim']
        b=trials[g,v,m]
        if (b['scheduled']!=256*n or b['usable']+b['missing']+b['unsupported']!=b['scheduled']
                or not b['shared']==v0['shared']<=b['usable'] or
                b['usable']-b['gained']!=v0['usable']-b['lost']):
            raise ValueError('unpaired report data')
        for prefix,size in [('own_',b['usable']),('shared_',b['shared'])]:
            if (b[prefix+'false']+b[prefix+'unresolved']>size or
                    (b[prefix+'mae_m'] is None)!=(size==0) or
                    any(not b[prefix+s+'15']<=b[prefix+s+'25']<=b[prefix+s+'40']<=size
                        for s in ('minus','plus'))):
                raise ValueError('invalid report metrics')
    groups=[('sky',SKIES),('config',SHOTS)]
    reconcile(poses,groups+[('phase',PHASES)])
    reconcile(trials,groups)
    reconcile(costs,groups)
    return sum(map(len,(poses,trials,costs)))


if __name__=='__main__':
    print('Checked',check(),'zoom summaries')
