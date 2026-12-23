"""Paired, restartable development trial of trajectory jumps and optical residuals."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
from time import perf_counter

from flight import Fleet
from .cadence_campaign import CASES,RATES,fingerprint,schedule,utc
from .cadence_report import verify_block
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier,write_once
from .step_replay import block
from .weather_campaign import lock,publish

ARMS = tuple(k for k in CASES if k not in ('silence','no_fix'))
ORDERS = (1,2)
BASELINE = ('alert_s','prior','usable','pre_alarm','wrong_link','unverified_link')


def design(source):
    plan = read(source/'plan.json')
    if (plan['cases']!=list(CASES) or plan['rates']!=list(RATES) or len(plan['clips'])!=24
            or not 1<=plan['repeats']<=100 or plan['code']!=fingerprint()):
        raise ValueError('incompatible reference plan or simulation code')
    files = ['airwatch/'+name+'.py' for name in ('step_campaign','step_replay','step_evidence',
             'cadence_report','weather_campaign','recordings','reserve_protocol')]
    return dict(source=identifier(plan),clips=plan['clips'],repeats=plan['repeats'],rates=list(RATES),
                cases=list(ARMS),orders=list(ORDERS),code={k:digest(PROJECT/k) for k in files})


def reference(obj,plan,seed,clip,hz):
    expected = dict(plan=plan['source'],seed=seed,clip=clip,hz=hz)
    rows = verify_block(obj,expected)
    # The 5 Hz reference arm in mismatched-rate blocks must never enter this comparison.
    return {r['case']:{k:r[k] for k in BASELINE} for r in rows
            if r['setting']==hz and r['case'] in ARMS}


def check(obj,key,paired):
    rows = obj['rows']
    if obj['key']!=key or obj['hash']!=identifier(rows):
        raise ValueError('changed step result')
    if [(r['case'],r['order']) for r in rows]!=[(k,m) for k in ARMS for m in ORDERS]:
        raise ValueError('missing or reordered step fits')
    for r in rows:
        if (r['seed']!=key['seed'] or r['hz']!=key['hz'] or r['baseline']!=paired[r['case']]
                or '_'.join((r['weather'],r['phase'],r['actor']))!=key['clip']):
            raise ValueError('unpaired results')
        if (r['peaks']+r['pre']>r['windows'] or r['peaks']<0 or r['pre']<0
                or (r['eligible'] and not r['delivered'])
                or ((r['guarded_aligned'] or r['event_aligned']) and not r['eligible'])):
            raise ValueError('impossible peak counts or opportunity')
        if ((r['correct_link'] or r['support']) and r['opt_status']!='available'
                or bool(r['peaks'])!=(r['opt_status']!='no_peak')
                or bool(r['peaks'])!=(r['peak_delay_s'] is not None)
                or r['time_guarded'] and r['guarded_delay_s']!=r['peak_delay_s']
                or r['guarded_aligned'] and r['guarded_delay_s'] is None):
            raise ValueError('inconsistent evidence')
        if r['peak_delay_s'] is not None and not 0<=r['peak_delay_s']<9:
            raise ValueError('invalid decision time')
        if r['guarded_delay_s'] is not None and not (r['peaks'] and r['peak_delay_s']<=r['guarded_delay_s']<9):
            raise ValueError('invalid guarded decision time')
        if r['peaks'] and r['delivered']:
            if (r['event_aligned']!=(r['onset_error_s']==0)
                    or abs(r['vector_error_m']**2-r['horizontal_error_m']**2-r['vertical_error_m']**2)>1.e-6):
                raise ValueError('inconsistent localization')
    return rows


def task(source,plan,tag,j,spec):
    seed,name,hz = spec
    base = read(source/'jobs'/f'{j:05d}.json')
    paired = reference(base,plan,seed,name,hz)
    key = dict(plan=tag,clip=name,seed=seed,hz=hz,reference=base['hash'])
    return key,paired


def evaluate(clip,fleet,key,paired):
    begin = perf_counter()
    rows = [dict(r,baseline=paired[r['case']])
            for r in block(clip,fleet,key['clip'],key['hz'],key['seed'],ARMS)]
    result = dict(key=key,rows=rows,hash=identifier(rows),seconds=perf_counter()-begin,
                  pid=os.getpid(),utc=utc().isoformat())
    check(result,key,paired)
    return result


def run(source,folder,until):
    if until.tzinfo is None or utc()>=until or source.resolve()==folder.resolve():
        raise ValueError('invalid time limit or destination')
    # Same compute lane as the source campaign. This also prevents duplicate step workers.
    with lock('cadence.lock'):
        plan = design(source)
        tasks = list(schedule(plan['clips'],plan['repeats']))
        if {f.name for f in (source/'jobs').glob('*.json')}!={f'{i:05d}.json' for i in range(len(tasks))}:
            raise ValueError('incomplete reference campaign')
        folder.mkdir(exist_ok=True)
        path = folder/'plan.json'
        if not path.exists():
            write_once(path,plan)
        if read(path)!=plan:
            raise ValueError('plan changed, use a new destination')
        tag = identifier(plan)
        jobs = folder/'jobs'
        jobs.mkdir(exist_ok=True)
        fleet = Fleet()
        for j,spec in enumerate(tasks):
            if utc()>=until:
                print('Time limit',utc(),flush=True)
                return
            key,paired = task(source,plan,tag,j,spec)
            dest = jobs/f'{j:05d}.json'
            if dest.exists():
                check(read(dest),key,paired)
                continue
            if shutil.disk_usage(folder).free<5*1024**3:
                raise RuntimeError('insufficient unused storage')
            camera = source/(key['clip']+'.json')
            if digest(camera)!=plan['clips'][key['clip']]:
                raise ValueError('changed camera inputs')
            obj = evaluate(read(camera),fleet,key,paired)
            tmp = dest.with_suffix('.tmp')
            tmp.write_text(json.dumps(obj,allow_nan=False),encoding='utf8')
            publish(tmp,dest)
            print(obj['utc'],j,*spec,round(obj['seconds'],2),flush=True)
        print('Complete',utc(),flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--until',required=True,type=datetime.fromisoformat)
    args = parser.parse_args()
    run(args.source,args.folder,args.until)
