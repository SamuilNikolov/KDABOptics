"""Replay signed geodetic errors against an independent camera track, one aircraft at a time."""
import argparse
from collections import defaultdict
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from sitegeo import llh,enu
from .displacement import Offset
from .integrity import Integrity
from .integrity_study import aligned,axes,percentile
from .recordings import read
from .reserve_protocol import digest,write_once
from .score import table

ONSET,END = 30,70
METHODS = ('angular','normalized','accumulated','correlation_adjusted','time_guarded')
CASES = [('nominal',0),('lag',0),('radial',150),('ramp',2),('ramp',5)]
CASES += [(axis,m) for axis in ('east','north','height','right') for m in (5,10,25,100)]
PROFILES = ('exact','independent3','independent6','correlated3')


def perturbations(seed,n,profile):
    sigma = dict(exact=0.,independent3=3.,independent6=6.,correlated3=3.)[profile]
    eps = np.random.default_rng(seed).normal(size=(n,3))*sigma
    if profile=='correlated3':
        for i in range(1,n):
            eps[i] = .9*eps[i-1]+np.sqrt(1.-.9**2)*eps[i]
    return eps,sigma


def shift(axis,m,eye,p,prior,elapsed):
    if axis=='nominal':
        return np.zeros(3)
    if axis=='lag':
        return prior-p
    if axis in ('east','north','height'):
        return np.eye(3)[('east','north','height').index(axis)]*m
    if axis=='ramp':
        return axes(p,eye)['right']*m*elapsed
    return axes(p,eye)[axis]*m


def acquire(data,base):
    """Use the historical five-report assignment. No oracle target selection."""
    c = Integrity()
    for f,p in zip(data['samples'][:ONSET-10],base):
        c.step(f['t'],f['observations'],p)
    return {link.key:k for k,link in c.links.items() if link.locked}


def evaluate(data,profile,seed,axis,m,base,track):
    samples = data['samples']
    key = data['target']
    eye = np.array(data['eye'])
    origin = samples[ONSET]['t']
    noise,sigma = perturbations(seed,len(samples),profile)
    monitor = Offset(sigma,correlation=.9 if profile=='correlated3' else 0.)
    row = dict(group=data['group'],phase=data['phase'],actor=data['actor'],profile=profile,
               seed=seed,axis=axis,magnitude=abs(m),sign=int(np.sign(m)),acquired=int(track is not None),
               visible=0,correct_link=0,wrong_link=0)
    for name in METHODS:
        row[name] = row[name+'_pre'] = None
    first = samples[ONSET]
    prior = base[ONSET][key]
    row.update(range_m=round(first['range_m'],2),aspect=round(first['aspect_deg'],3),
               lon=float(llh(prior['enu'])[0]),
               lat=float(llh(prior['enu'])[1]),ellipsoid_m=float(llh(prior['enu'])[2]),
               **{k:prior[k] for k in ('heading_deg','pitch_deg','roll_deg','ground_speed_mps')})
    previous = None
    for i in range(ONSET-10,END):
        f = samples[i]
        actual = base[i][key]['enu']
        elapsed = f['t']-origin
        o = next((o for o in f['observations'] if o['track']==track),None)
        if o is None:
            continue
        if previous is not None and f['t']-previous>=.65:
            break
        previous = f['t']
        delta = (shift(axis,m,eye,actual,base[i-1][key]['enu'],elapsed) if i>=ONSET else np.zeros(3))
        # Materialize a WGS84 packet. No injected displacement is an estimator input.
        p = actual+delta+noise[i]
        report = enu(*llh(p))
        out = monitor.step(f['t'],o,report,fit=i==END-1)
        if out['status']!='measured':
            continue
        for name in METHODS:
            col = name if i>=ONSET else name+'_pre'
            if out[name] and row[col] is None:
                row[col] = round(elapsed,5)
        if i<ONSET:
            continue
        row['visible'] += 1
        # The reference link is accessed only after the comparison.
        j = next(j for j,v in enumerate(f['observations']) if v['track']==track)
        ref = f['reference'][j]
        row['correct_link'] += int(ref==key)
        row['wrong_link'] += int(ref is not None and ref!=key)
        if i!=END-1 or ref!=key:
            continue
        # Independent scoring against exact simulated pose, including missed outcomes.
        local = axes(actual,eye)
        truth = np.array([local['right']@delta,local['up']@delta])
        row.update(expected_east_m=delta[0],expected_north_m=delta[1],expected_up_m=delta[2],
                   expected_transverse_m=float(np.linalg.norm(truth)),
                   measured_right_m=out['right_m'],measured_up_m=out['up_m'],
                   vector_error_m=float(np.linalg.norm([out['right_m'],out['up_m']]-truth)))
        if 'mean_up_m' in out:
            row['sum_error_m'] = float(np.linalg.norm([out['mean_right_m'],out['mean_up_m']]-truth))
        model = out.get('constant_offset')
        row['fit_status'] = model['status'] if model else 'no_fit'
        if model and 'enu_m' in model:
            row.update(sigma_m=model['worst_sigma_m'],fit_east_m=model['enu_m'][0],
                       fit_north_m=model['enu_m'][1],fit_up_m=model['enu_m'][2],
                       fit_error_m=float(np.linalg.norm(model['enu_m']-delta)),
                       fit_height_error_m=abs(model['vertical_m']-delta[2]))
        if 'span_enu_m' in out:
            row['span_error_m'] = float(np.linalg.norm(out['span_enu_m']-delta))
            row['span_height_error_m'] = abs(out['span_enu_m'][2]-delta[2])
    return row


def summary(rows):
    grouped = defaultdict(list)
    for r in rows:
        grouped[r['profile'],r['axis'],r['magnitude']].append(r)
    for (profile,axis,m),items in sorted(grouped.items()):
        result = dict(profile=profile,axis=axis,magnitude=m,windows=len(items),
                      acquired=sum(r['acquired'] for r in items),
                      wrong=sum(r['wrong_link']>0 for r in items),
                      linked_at_end=sum('vector_error_m' in r for r in items),
                      accepted=sum(r.get('fit_status')=='conditional' for r in items))
        for name in METHODS:
            delays = [r[name] for r in items if r[name] is not None]
            result[name] = len(delays)
            result[name+'_pre'] = sum(r[name+'_pre'] is not None for r in items)
            result[name+'_median_s'] = percentile(delays,50)
        for name in ('vector_error_m','sum_error_m','fit_error_m','span_error_m','fit_height_error_m',
                     'span_height_error_m','expected_transverse_m','sigma_m'):
            vals = [r[name] for r in items if name in r]
            result[name+'_n'] = len(vals)
            for q in (50,95):
                result[name+'_p'+str(q)] = percentile(vals,q)
        yield result


def run(folder,out):
    if out.exists():
        raise FileExistsError(out)
    meta = read(folder/'manifest.json')
    rows = []
    for j,(name,checksum) in enumerate(sorted(meta['clips'].items())):
        if digest(folder/name)!=checksum:
            raise ValueError('changed input clip')
        data = read(folder/name)
        base = aligned(data)
        track = acquire(data,base).get(data['target'])
        for profile,(axis,size) in product(PROFILES,CASES):
            for sign in ((-1,1) if size else (1,)):
                rows.append(evaluate(data,profile,20261223+j,axis,size*sign,base,track))
        print(name,len(rows),flush=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp)/'study'
        stage.mkdir()
        table(stage/'windows.csv',rows)
        table(stage/'summary.csv',list(summary(rows)))
        for f in stage.glob('*.csv'):
            f.write_bytes(f.read_bytes().replace(b'\r\n',b'\n'))
        write_once(stage/'manifest.json',dict(inputs=digest(folder/'manifest.json'),
                   code={n:digest(Path(__file__).with_name(n+'.py'))
                         for n in ('integrity','integrity_study','displacement','displacement_study')},
                   lf_tables={f.name:digest(f) for f in stage.glob('*.csv')}))
        stage.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('data',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    run(a.data,a.out)
