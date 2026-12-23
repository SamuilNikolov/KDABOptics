"""Re-use exact Refit895/896 development receipts. No re-detection, relabeling or new seeds."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from . import refit_report as earlier,refit_stats,local_replay
from .conditional_allowance import FITS,SHAPES,parameters,summarize
from .check_archive import METRICS,read,verify_files
from .reserve_protocol import digest,identifier,write_once
from .score import table


def collect(root,kind):
    if kind=='analytic':
        trial = earlier.trial
        folder = root/'Refit895'
        plan,tasks = trial.design(),list(trial.prior.tasks())
        base = METRICS/'refit_895'
    elif kind=='images':
        trial = earlier.camera
        folder = root/'Refit896'
        plan,tasks,refs = trial.design(root/'Cadence836',root/'Block891')
        base = METRICS/'refit_896'
    else:
        raise ValueError('expected recorded or analytical study')
    verify_files(base)
    meta = read(base/'manifest.json')
    if meta['plan']!=plan or plan!=read(folder/'plan.json'):
        raise ValueError('changed analysis inputs')
    signatures = []
    def stream():
        for s,r in local_replay.collect(folder,tasks,trial.validate):
            signatures.append(identifier([s,r]))
            yield s,r
    if kind=='analytic':
        groups = earlier.analytical(stream())
        if refit_stats.calibration(groups)!=meta['calibration']:
            raise ValueError('calibration changed')
    else:
        entries = list(stream())
        groups = earlier.images(entries,refs)
        weather = sorted({s['clip'].rsplit('_',2)[0] for s,r in entries})
        for wx in weather:
            sub = earlier.images([(s,r) for s,r in entries if s['clip'].rsplit('_',2)[0]==wx],refs)
            groups.update({(wx,*k[1:]):v for k,v in sub.items()})
    if identifier(signatures)!=meta['rows']:
        raise ValueError('different original receipts')
    return groups


def measure(groups):
    for (family,part,p,ms,axis,size,m),values in groups.items():
        if m not in FITS or axis in refit_stats.EXCLUDE:
            continue
        x,flags = refit_stats.measures(values)
        v = flags['measured']
        if v.any():
            yield (family,part,p,ms,axis,size,m),np.stack([x[k][v] for k in
                ('time_error','scale','nearest','up_min')])


def fit(groups):
    sets = defaultdict(list)
    for (family,part,p,ms,axis,size,m),sample in measure(groups):
        if family in ('circuit','maneuver') and part=='calibration':
            sets[m,p].append(sample[:2])
    return {m:parameters([np.hstack(sets[m,p]) for p in earlier.trial.PROFILES]) for m in FITS}


def panels(groups,params):
    parts = defaultdict(list)
    for (family,part,p,ms,axis,size,m),sample in measure(groups):
        scope = 'analytic' if family in ('circuit','maneuver') else family
        for key in [(scope,part,p,'all','all',0,m),(scope,part,p,str(ms),axis,size,m)]:
            parts[key].append(sample)
    for (scope,part,p,ms,axis,size,m),samples in sorted(parts.items()):
        data = np.hstack(samples)
        for shape in SHAPES:
            yield dict(scope=scope,part=part,profile=p,delay_ms=ms,axis=axis,size=size,method=m,
                       shape=shape,**summarize(data,m,shape,params[m][shape]))


def publish(root,out):
    if out.exists():
        raise FileExistsError(out)
    inputs = collect(root,'analytic')
    params = fit(inputs)
    data = list(panels(inputs,params))
    del inputs
    data.extend(panels(collect(root,'images'),params))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,data)
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(experiment='allowance899',split='development',params=params,
            sources={k:digest(METRICS/k/'manifest.json') for k in ('refit_895','refit_896')},
            code={k:digest(Path(__file__).with_name(k+'.py')) for k in
                  ('conditional_allowance','allowance_report','refit_report','refit_stats')},
            lf_tables={path.name:digest(path)}))
        from .check_allowance import audit
        print('Verified',audit(dest))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--publish',type=Path,required=True)
    a = p.parse_args()
    publish(a.root,a.publish)
