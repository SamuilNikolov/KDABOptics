"""Reconcile archived first alerts and measure paired refits on calibration and transfer stations."""
import argparse
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from . import refit_camera as camera,refit_trials as trial,local_replay,refit_stats as stats
from .check_archive import METRICS,verify_files
from .check_refit import audit
from .recordings import read
from .reserve_protocol import digest,identifier,write_once
from .score import table


def partition(spec):
    return 'calibration' if spec['replicate']%4<2 else 'transfer'


def analytical(entries):
    groups = defaultdict(list)
    for s,item in entries:
        for p,arms in item['profiles'].items():
            for ms,row in arms.items():
                n = len(trial.CASES)
                empty = np.full((n,len(stats.NAMES)),np.nan)
                empty[:,1:4] = (int(row['early']),0,0)
                if not row['early']:
                    empty[:,0] = row['time']
                    empty[:,2] = int(row['time'][0] is None)
                    empty[:,3] = np.isfinite(empty[:,0])
                for m in trial.METHODS:
                    values = empty.copy()
                    if not row['early']:
                        for k,v in row[m].items():
                            values[:,stats.NAMES.index(k)] = v
                        if m!='enu':
                            values[np.array(row['size'],float)<.1,stats.NAMES.index('aligned')] = 0.
                    groups[s['family'],partition(s),p,int(ms),m].append(values)
    result = {}
    for key,station_rows in groups.items():
        array = np.stack(station_rows)
        for i,c in enumerate(trial.CASES):
            result[(*key[:-1],*c,key[-1])] = array[:,i]
    return result


def images(entries,refs):
    groups = defaultdict(list)
    for s,item in entries:
        baseline = refs[identifier(s)]
        for c in camera.CASES:
            r = item[c]
            original = baseline[c]['methods'][camera.POLICY]['first']
            checked = camera.score(baseline,c,camera.POLICY)['checked']
            raw = original is not None
            if (r['state']!=('checked' if checked else 'unchecked' if raw else 'silent')
                    or checked and r['original']!=original):
                raise ValueError('changed original camera decisions')
            for m in trial.METHODS:
                observed = dict(raw=float(raw),quiet=float(checked),early=0.)
                if checked:
                    observed['time'] = original['time']
                    if m=='original':
                        observed.update(error=original['error'],aligned=float(original['aligned']))
                    elif r['fit']['status']=='measured':
                        observed.update(r['fit'][m])
                groups['image','transfer',s['profile'],200 if c=='mixed' else 0,c,0,m].append(
                    [observed.get(k,np.nan) for k in stats.NAMES])
    return {k:np.asarray(v) for k,v in groups.items()}


def publish(mode,root,out):
    if out.exists():
        raise FileExistsError(out)
    calibration_path = METRICS/'refit_895'
    if mode=='analytic':
        plan,jobs = trial.design(),list(trial.prior.tasks())
        validate,folder = trial.validate,root/'Refit895'
    elif mode=='images':
        plan,jobs,refs = camera.design(root/'Cadence836',root/'Block891')
        validate,folder = camera.validate,root/'Refit896'
    else:
        raise ValueError('unknown study')
    if plan!=read(folder/'plan.json'):
        raise ValueError('changed experiment')
    hashes = []
    def stream():
        for key,r in local_replay.collect(folder,jobs,validate):
            hashes.append(identifier([key,r]))
            yield key,r
    if mode=='analytic':
        groups = analytical(stream())
        factors = stats.calibration(groups)
        source = METRICS/'adaptive_893'
    else:
        groups = images(stream(),refs)
        verify_files(calibration_path)
        meta = read(calibration_path/'manifest.json')
        factors = meta['calibration']
        source = METRICS/'block_891'
    verify_files(source)
    result = list(stats.report(groups,factors))
    with TemporaryDirectory(dir=out.parent) as tmp:
        dest = Path(tmp)/'tables'
        dest.mkdir()
        path = dest/'summary.csv'
        table(path,result)
        path.write_bytes(path.read_bytes().replace(b'\r\n',b'\n'))
        write_once(dest/'manifest.json',dict(plan=plan,jobs=len(hashes),rows=identifier(hashes),
            source=digest(source/'manifest.json'),calibration=factors,
            report=digest(Path(__file__)),stats=digest(Path(stats.__file__)),lf_tables={path.name:digest(path)}))
        print('Verified',audit(mode,dest))
        dest.rename(out)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('analytic','images'))
    p.add_argument('root',type=Path)
    p.add_argument('--publish',required=True,type=Path)
    a = p.parse_args()
    publish(a.mode,a.root,a.publish)
