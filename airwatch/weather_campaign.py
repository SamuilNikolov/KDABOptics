"""Bounded, resumable local experiments. Run once per workstation, from the repo root."""
import argparse
from contextlib import contextmanager
import csv
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from .weather_data import ROOT, TRAIN, VALIDATION, MODES
from .recordings import STORE, read

LOGS = ROOT/'jobs'


def now():
    return datetime.now(timezone.utc)


@contextmanager
def lock(filename='worker.lock'):
    LOGS.mkdir(parents=True,exist_ok=True)
    with (LOGS/filename).open('a+b') as f:
        f.seek(0)
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(f,fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def publish(tmp,dest):
    # Windows readers (e.g. the live dashboard) can briefly deny rename.
    # Retry sharing violations only. Preserve any other I/O failure.
    for delay in (.01,.02,.04,.08,.16,.32,.64,1.28):
        try:
            tmp.replace(dest)
            return
        except PermissionError:
            time.sleep(delay)
    tmp.replace(dest)


def event(stage,**info):
    row = dict(t=now().isoformat(),pid=os.getpid(),stage=stage,**info)
    msg = json.dumps(row,allow_nan=False)
    print(msg,flush=True)
    with (LOGS/'history.jsonl').open('a',encoding='utf8') as f:
        print(msg,file=f)
    tmp = LOGS/'status.tmp'
    tmp.write_text(msg,encoding='utf8')
    try:
        publish(tmp,LOGS/'status.json')
    except PermissionError as exc:
        # History is authoritative. A stale dashboard must not lose a job.
        print(now(),'status unavailable',exc,file=sys.stderr,flush=True)


def score(name,detector=None,segment=None,head=None,sweep='persistent',groups=('WX_Heavy',),
          stride=3,center=True):
    args = ['score','--name','weather/'+name,'--stride',str(stride),'--sweep',sweep,
            '--backend','cpu','--groups',*groups]
    if detector:
        args.extend(['--weights',str(ROOT/detector/'detail.onnx')])
    if segment:
        args.extend(['--segment',str(ROOT/segment/'mask.onnx')])
    if head:
        args.extend(['--outline',str(ROOT/head/'outline.onnx')])
    if center:
        args.append('--centerline')
    return name,args,ROOT/name/'summary.csv'


def recipe(name,kind,seed,policy,epochs=18,groups=TRAIN):
    args = ['weather_train',name,kind,'--epochs',str(epochs),'--seed',str(seed),'--policy',policy,
            '--groups',*groups]
    return name+'_'+kind,args,ROOT/name/('detail.onnx' if kind=='detector' else 'mask.onnx')


def head(name,segment,seed,weight,consistency,width=1,plain=False):
    args = ['weather_head',name,segment,'--seed',str(seed),'--twin-weight',str(weight),
            '--consistency',str(consistency),'--width',str(width)]
    if plain:
        args.append('--plain')
    return name+'_outline',args,ROOT/name/'outline.onnx'


def stress(name,segment=None,model=None):
    args = ['weather_eval',name]
    if segment:
        args.extend(['--segment',segment])
    if model:
        args.extend(['--head',model])
    return name+'_stress',args,ROOT/name/'stress.csv'


def prepare(group,mode):
    label = group+'_'+mode
    return 'prepare_'+label,['weather_data',group,mode],ROOT/'patches'/label


def designs(seed):
    # Primary ablations use identical train/validation clips. The two reserve skies
    # remain sealed for a fresh evaluation after model selection.
    suffix = str(seed)
    generic = 'Generic'+suffix
    robust = 'Robust'+suffix
    standard = 'Standard'+suffix
    edge = 'Edge'+suffix
    twin = 'Twin'+suffix
    modes = ('M4','M6')
    yield recipe(robust,'detector',seed,'random')
    yield score('Detection'+suffix,robust)
    yield recipe(edge,'segment',seed,'edge')
    yield head(twin,edge,seed,1.8,3.)
    yield stress(twin,edge,twin)
    yield score('Joint'+suffix,robust,edge,twin)
    yield score('Transfer'+suffix,robust,edge,twin,groups=modes)
    yield recipe(generic,'detector',seed,'plain')
    yield score('NoAugDetect'+suffix,generic)
    yield score('NoAugJoint'+suffix,generic,edge,twin)
    yield recipe(standard,'segment',seed,'random')
    yield head(standard,standard,seed,1.,1.5)
    yield stress(standard,standard,standard)
    yield score('StandardJoint'+suffix,robust,standard,standard)
    yield head('Balanced'+suffix,edge,seed,1.,1.5)
    yield stress('Balanced'+suffix,edge,'Balanced'+suffix)
    yield score('BalancedJoint'+suffix,robust,edge,'Balanced'+suffix)
    yield head('Unpaired'+suffix,edge,seed,1.,0.,plain=True)
    yield stress('Unpaired'+suffix,edge,'Unpaired'+suffix)
    yield score('UnpairedJoint'+suffix,robust,edge,'Unpaired'+suffix)
    yield head('Wide'+suffix,edge,seed,1.8,3.,width=2)
    yield stress('Wide'+suffix,edge,'Wide'+suffix)
    yield score('WideJoint'+suffix,robust,edge,'Wide'+suffix)
    yield score('BasicJoint'+suffix,robust,edge,twin,sweep='basic')
    yield score('SensitiveJoint'+suffix,robust,edge,twin,sweep='sensitive')
    yield score('FullRate'+suffix,robust,edge,twin,stride=1)
    yield score('FullTransfer'+suffix,robust,edge,twin,groups=modes,stride=1)


def program(seeds):
    for key in TRAIN[:4]:
        for m in MODES:
            yield prepare(key,m)
    yield recipe('FourWeather','detector',809,'random',groups=TRAIN[:4])
    for key in TRAIN[4:]+VALIDATION:
        for m in MODES:
            yield prepare(key,m)
    for sweep in ('basic','persistent','sensitive'):
        yield score('Baseline_'+sweep,sweep=sweep)
    yield score('FirstWeather','FourWeather')
    yield stress('Original')
    for seed in seeds:
        yield from designs(seed)


def summary(path):
    rows = list(csv.DictReader(path.open(encoding='utf8')))
    if not rows:
        raise ValueError('empty result')
    if 'scenario' in rows[0]:
        return {r['scenario']:[int(r[k]) for k in ('n','accepted','correct','paired','switches','coverage_changes')]
                for r in rows if r['actor']=='all' and float(r['window_s'])==1.2 and float(r['threshold'])==.39}
    metrics = {}
    for key,sub in [('all',rows),('diamonds',[r for r in rows if r['actor'] in ('DA42','DA62')])]:
        if not sub:
            continue
        metrics[key] = {k:sum(int(r[k]) for r in sub) for k in
                        ('frames','found','identified','correct','visual_identified','visual_correct','other_tracks')}
    metrics['worst_clip_p95_ms'] = max(float(r['ms95']) for r in rows)
    return metrics


def run_job(job,until):
    name,args,target = job
    record = LOGS/(name+'.json')
    if record.exists() and target.exists():
        if read(record)['args']!=args:
            raise ValueError('job definition changed, choose a new job name '+name)
        return
    if shutil.disk_usage(ROOT).free<10*1024**3:
        raise RuntimeError('less than 10 GiB free')
    if args[0]=='weather_data':
        group = args[1]+'_'+args[2]
        path = STORE/group/'state.json'
        begin = time.monotonic()
        while True:
            try:
                state = read(path)['stage']
            except (FileNotFoundError,json.JSONDecodeError):
                state = None
            if state=='complete':
                break
            if state=='failed' or time.monotonic()-begin>1800 or now()>=until:
                raise RuntimeError('missing or failed capture '+group)
            if time.monotonic()-begin<2:
                event('awaiting capture',name=name)
            time.sleep(10)
    start = time.monotonic()
    with (LOGS/(name+'.log')).open('a',encoding='utf8') as f:
        cmd = [sys.executable,'-u','-m','airwatch.'+args[0],*args[1:]]
        with subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,
                              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as child:
            event('running',name=name,child=child.pid,args=args)
            code = child.wait()
    if code or not target.exists():
        raise RuntimeError('failed '+name+' exit '+str(code))
    values = summary(target) if target.suffix=='.csv' else {}
    if args[0]=='score':
        n = sum(len(list(STORE.glob(g+'*/*/Live.mp4'))) for g in args[args.index('--groups')+1:]
                if not g.startswith('-') and (g.startswith('WX_') or g in ('M4','M6','M7')))
        if n<10:
            raise RuntimeError('incomplete footage for '+name)
    result = dict(name=name,args=args,elapsed_s=round(time.monotonic()-start,2),metrics=values)
    tmp = record.with_suffix('.tmp')
    tmp.write_text(json.dumps(result,allow_nan=False),encoding='utf8')
    publish(tmp,record)
    event('complete',**result)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--until',required=True,help='UTC date and time including zone, finish the active job before stopping')
    p.add_argument('--seeds',nargs='+',type=int,default=list(range(811,823)))
    p.add_argument('--plan',action='store_true')
    args = p.parse_args()
    until = datetime.fromisoformat(args.until)
    if until.tzinfo is None or not 0<(until-now()).total_seconds()<=86400:
        p.error('choose an explicit end time within the next 24 hours')
    if args.plan:
        for name,params,_ in program(args.seeds):
            print(name,params[0])
        return
    for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):
        os.environ[key]='2'
    with lock():
        event('starting',until=until.isoformat(),seeds=args.seeds)
        try:
            for job in program(args.seeds):
                if now()>=until:
                    event('time reached',next_job=job[0])
                    return
                run_job(job,until)
            event('all designs complete')
        except Exception as error:
            event('interrupted',error=str(error))
            raise


if __name__=='__main__':
    main()
