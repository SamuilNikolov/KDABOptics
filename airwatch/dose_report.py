"""Directional sensitivity, first alert error and sustained 90% response levels."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from . import local_replay
from .dose_campaign import GRID,METRES,METHODS,design,validate
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table


def subsets(g):
    r = g['range_m']
    a = g['aspect_deg']
    return ['all',
            'near' if r<1000 else 'middle' if r<2500 else 'far',
            'nose' if a<45 else 'side' if a<135 else 'tail',
            'banked' if abs(g['bank_deg'])>=10 else 'level']


def matrices(group,method):
    get = lambda key: np.asarray([a['methods'][method][key] for a in group])
    times = get('first_s')
    yes = times>=0.
    quiet = (~get('early') & ~yes[:,0])[:,None]
    eligible = quiet & yes
    eligible[:,[k in ('control','radial') for k,d in GRID]] = False
    signed = eligible & get('aligned')
    return dict(raw=yes,paired=eligible,signed=signed,
                by_2s=signed & (times<=2.),by_5s=signed & (times<=5.),
                covered=get('covered'),quiet=int(quiet.sum()),
                time_s=np.where(eligible,times,np.nan),
                first_error_m=np.where(eligible,get('first_error'),np.nan),
                late_lower_m=get('late_lower'))


def quantiles(out,k,x):
    use = np.isfinite(x).any(axis=0)
    q = np.full((2,x.shape[1]),np.nan)
    if use.any():
        q[:,use] = np.nanpercentile(x[:,use],[50,95],axis=0)
    for tag,v in zip(('p50','p95'),q,strict=True):
        out[k+'_'+tag] = [round(float(a),5) if np.isfinite(a) else None for a in v]


def panel(group,method):
    x = matrices(group,method)
    stats = {k:x[k].sum(axis=0).tolist() for k in ('raw','paired','signed','by_2s','by_5s','covered')}
    for k in ('time_s','first_error_m','late_lower_m'):
        quantiles(stats,k,x[k])
    for k in ('late_truth','late_error'):
        quantiles(stats,k+'_m',np.array([a[k] for a in group]))
    for i,(direction,metres) in enumerate(GRID):
        yield dict(direction=direction,metres=metres,windows=len(group),quiet=x['quiet'],
                   **{k:v[i] for k,v in stats.items()})


def level(rows,k):
    """Smallest tested dose where every greater one also meets the threshold."""
    if tuple(a['metres'] for a in rows)!=METRES:
        raise ValueError('incomplete dose series')
    result = None
    for r in reversed(rows):
        if 10*r[k]<9*r['windows']:
            break
        result = r['metres']
    return result


def summaries(data):
    groups = defaultdict(list)
    stations = {}
    for spec,obj in data:
        key = spec['actor'],spec['phase'],spec['seed']
        g = obj['geometry']
        if stations.setdefault(key,g)!=g:
            raise ValueError('changed paired station')
        c,h = spec['condition'],spec['delay_ms']
        scopes = ['all']
        if c=='matched' and not h:
            scopes = subsets(g)+[spec['phase'],spec['actor']]
        for s in scopes:
            groups[c,h,s].append(obj)
    measurements,levels = [],[]
    for (c,h,s),group in sorted(groups.items()):
        for method in METHODS if s=='all' else ('fast',):
            base = dict(condition=c,delay_ms=h,scope=s,method=method)
            by_direction = defaultdict(list)
            for row in panel(group,method):
                measurements.append(dict(base,**row))
                if row['metres']:
                    by_direction[row['direction']].append(row)
            for direction,series in by_direction.items():
                levels.append(dict(base,direction=direction,windows=len(group),quiet=series[0]['quiet'],
                                   at_2s=level(series,'by_2s'),at_5s=level(series,'by_5s'),
                                   at_9s=level(series,'signed')))
    return measurements,levels


def publish(folder,out):
    if out.exists():
        raise FileExistsError(out)
    plan,tasks = design()
    if plan!=read(folder/'plan.json'):
        raise ValueError('changed study')
    data = list(local_replay.collect(folder,tasks,validate))
    summary,levels = summaries(data)
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        hashes = {}
        for name,rows in [('summary.csv',summary),('levels.csv',levels)]:
            path = dest/name
            table(path,rows)
            path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
            hashes[name] = digest(path)
        write_once(dest/'manifest.json',dict(plan=plan,blocks=len(data),
                   windows=len(data)*len(GRID)*len(METHODS),
                   hashes=identifier([identifier(block) for block in data]),
                   report=digest(Path(__file__)),lf_tables=hashes))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.folder,a.publish)
