"""Validate stereo corrections against the original signed radio and 10 Hz vote studies."""
import csv
from math import isfinite

from .anchor_offsets import METHODS
from .check_view_votes import TYPES
from .check_weather_grid import ROOT,SKIES,PROFILES,CONFIGS

OPT=('along_m_mae','vertical_m_mae','speed_mps_mae','along_bias_m')
RAD=('radio_bias_m','radio_mae_m')


def table(file,keys):
    rows={}
    with file.open(newline='') as f:
        for r in csv.DictReader(f,strict=True):
            index=tuple(r.pop(k) for k in keys)
            if index in rows or None in r or None in r.values():
                raise ValueError('duplicate or malformed group')
            item={}
            for k,v in r.items():
                numeric=k.endswith(OPT+RAD+('_px',))
                x=(float(v) if v else None) if numeric else int(v)
                if x is not None and (not isfinite(x) or x<0 and 'bias' not in k):
                    raise ValueError('invalid metric')
                item[k]=x
            rows[index]=item
    return rows


def reconcile(total,parts):
    for key,value in total.items():
        prefix='shared_' if key.startswith('shared_') else ''
        field=key.removeprefix('shared_')
        if field in OPT+RAD:
            denom=prefix+('positions' if field in OPT else 'usable')
            expected=sum(r[denom]*(r[key] or 0.) for r in parts)/total[denom]
            if abs(value-expected)>.0000011:
                raise ValueError('inconsistent mean')
        elif key!='passages' and sum(r[key] for r in parts)!=value:
            raise ValueError('inconsistent totals')


def check(root=ROOT):
    data=table(root/'anchor_comparison.csv',('profile','method','grouping','value'))
    points=table(root/'anchor_pixels.csv',('profile','method','eye','aircraft'))
    with (root/'directional_error.csv').open(newline='') as f:
        original={(r['profile'],r['grouping'],r['value']):r for r in csv.DictReader(f) if r['method']=='paired'}
    with (root/'view_votes.csv').open(newline='') as f:
        vote={(r['profile'],r['value']):r for r in csv.DictReader(f)
              if r['grouping']=='weather' and r['rule']=='either' and r['schedule']=='all'}
    if len(data)!=308 or len(points)!=140:
        raise ValueError('wrong result grid')
    for (p,method,group,value),r in data.items():
        base=data[p,'anchor',group,value]
        if not (r['ticks']==131*r['recordings'] and r['scheduled']==256*r['recordings']
                and r['scheduled']==sum(r[k] for k in ('usable','unsupported','early_short','late_short'))
                and r['shared_positions']==base['shared_positions']<=r['positions']<=r['ticks']
                and r['shared_usable']==base['shared_usable']<=r['usable']<=r['scheduled']):
            raise ValueError('bad support')
        for prefix in ('','shared_'):
            for field in OPT+RAD:
                if (r[prefix+field] is None)!=(r[prefix+('positions' if field in OPT else 'usable')]==0):
                    raise ValueError('missing or spurious error')
            n=r[prefix+'usable']
            if r[prefix+'false_direction']+r[prefix+'unresolved']>n:
                raise ValueError('impossible controls')
            for sign in ('minus','plus'):
                if not r[prefix+sign+'15']<=r[prefix+sign+'25']<=r[prefix+sign+'40']<=n:
                    raise ValueError('invalid response')
        if method=='anchor' and group!='config':
            ref=original[p,group,value]
            if any(r[k]!=int(ref[k]) for k in ('usable','early_short','late_short','minus15','plus15',
                                             'minus25','plus25','minus40','plus40')):
                raise ValueError('unmatched histories')
            for k in ('bias_m','mae_m'):
                if r['radio_'+k]!=(float(ref[k]) if ref[k] else None):
                    raise ValueError('original errors changed')
            if group=='sky' and r['positions']!=int(vote[p,value]['supported']):
                raise ValueError('different optical counts')
    for p in PROFILES:
        for m in METHODS:
            total=data[p,m,'all','all']
            if total['recordings']!=55 or total['passages']!=9:
                raise ValueError('missing recording')
            for group,values in [('sky',SKIES),('aircraft',TYPES),('config',CONFIGS)]:
                reconcile(total,[data[p,m,group,v] for v in values])
            for aircraft in TYPES:
                for eye in ('a','b'):
                    r=points[p,m,eye,aircraft]
                    if not r['valid']<=r['observations']==points[p,'anchor','a',aircraft]['observations']:
                        raise ValueError('different input pixels')
                    if m=='projected' and (r['mae_x_px'] or r['mae_y_px']):
                        raise ValueError('reference discrepancy')
    return len(data)+len(points)


if __name__=='__main__':
    print('Checked',check(),'stereo comparisons')
