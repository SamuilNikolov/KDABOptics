"""Evaluate exported models as they arrive, independently of the training queue."""
import argparse
import csv
from datetime import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time

from .weather_campaign import ROOT, LOGS, now, lock, publish
from .weather_report import summarize
from .recordings import read, MODELS

QUEUE = ROOT/'follow'


def candidates(done):
    seeds = sorted({m[1] for k in done if (m:=re.fullmatch(r'Robust(\d+)_detector',k))},reverse=True)
    for seed in seeds:
        for kind in ('Twin','Standard','Balanced','Unpaired','Wide'):
            mask = ('Standard' if kind=='Standard' else 'Edge')+seed
            if mask+'_segment' in done and kind+seed+'_outline' in done:
                yield kind+seed,'Robust'+seed,mask,kind+seed
    for seed in seeds:
        yield 'Detect'+seed,'Robust'+seed,None,None


def tasks(done):
    for label,detector,segment,head in candidates(done):
        opts = ['--groups','WX_Heavy','--sweep','timed','--weights',str(ROOT/detector/'detail.onnx')]
        if head:
            opts += ['--segment',str(ROOT/segment/'mask.onnx'),'--outline',str(ROOT/head/'outline.onnx')]
        name = 'LiveRate'+label
        yield name,['score','--name','weather/'+name,'--stride','1','--backend','cpu',*opts]
        name = 'PaintCheck'+label
        yield name,['paint_replay','--name',name,'--models','DA42','DA62','--stride','3',*opts]


def metrics(folder,paint):
    with (folder/('full_paint.csv' if paint else 'summary.csv')).open(encoding='utf8') as f:
        rows = list(csv.DictReader(f))
    phases = ('WX_Heavy_departure','WX_Heavy_landing')
    if paint:
        expected = {(phase,actor,v) for phase in phases for actor in ('DA42','DA62')
                    for v in ('original','red','blue','white','stripe','neutral')}
        if len(rows)!=len(expected) or {(r['group'],r['model'],r['variant']) for r in rows}!=expected:
            raise ValueError('incomplete Diamond paint trial')
        return {v:{k:sum(int(r[k]) for r in rows if r['variant']==v)
                    for k in ('n','correct','paired','switches','decision_changes','detection_changes')}
                for v in sorted({r['variant'] for r in rows})}
    if len(rows)!=10 or {(r['clip'].split('/')[0],r['actor']) for r in rows}!={
            (phase,actor) for phase in phases for actor in MODELS}:
        raise ValueError('incomplete full rate trial')
    if any(r['stride']!='1' or r['sweep']!='timed' for r in rows):
        raise ValueError('unexpected replay settings')
    return {**{k:summarize([r for r in rows if k=='all' or r['actor']==k],'visual_')
               for k in ('all','DA42','DA62')},'p95':max(float(r['ms95']) for r in rows)}


def atomic(dest,message):
    tmp = dest.with_suffix('.pending')
    tmp.write_text(message,encoding='utf8')
    publish(tmp,dest)


def progress(path):
    if not path.exists():
        return 'starting',0
    with path.open('rb') as f:
        f.seek(max(0,path.stat().st_size-2048))
        lines = f.read().decode('utf8',errors='replace').strip().splitlines()
    return (lines[-1][:130] if lines else 'starting'),max(0,int(time.time()-path.stat().st_mtime))


def transitions(events):
    """Log launch delays, separately from waits for a recording or a restart."""
    handoffs,waits,restarts = [],[],[]
    previous = None
    for event in events:
        if previous:
            elapsed = (datetime.fromisoformat(event['t'])-datetime.fromisoformat(previous['t'])).total_seconds()
            if event['stage']=='starting':
                restarts.append(elapsed)
            elif event['stage']=='running':
                if previous['stage']=='complete':
                    handoffs.append(elapsed)
                elif previous['stage']=='awaiting capture':
                    waits.append(elapsed)
        previous = event
    return handoffs,waits,restarts


def activity(active,until):
    state = read(LOGS/'status.json')
    name = state.get('name','')
    lines = ['# KDAB local compute','',f"Checked {now():%Y-%m-%d %H:%M:%S} UTC. Queue closes at {until:%Y-%m-%d %H:%M} UTC.",
             '',f"Training queue · {state['stage']} · {name}",
             f"Replay queue · {active or 'waiting for the next completed model'}",'']
    with (LOGS/'history.jsonl').open(encoding='utf8') as f:
        gaps,waits,restarts = transitions(json.loads(s) for s in f if s.endswith('\n'))
    lines.extend([f"Training queue · {len(gaps)} direct handoffs · longest {1000*max(gaps,default=0):.0f} ms · "
                  f"{sum(waits):.1f} s waiting for renders · {len(restarts)} restarts.",
                  "These intervals measure job handoffs. They do not measure CPU utilization.",''])
    if state['stage']=='interrupted':
        lines.append(f"**Training interrupted.** {state.get('error','Check worker.err')}")
    for key,folder in [(name,LOGS),(active,QUEUE)]:
        if not key or key=='finished':
            continue
        line,age = progress(folder/(key+'.log'))
        flag = ' **Check for a stall**' if age>=180 else ''
        lines.extend([f'{key} · last log update {age} seconds ago.{flag}','',f'    {line}',''])
    lines += ['### Heavy rain at full frame rate','',
              'Correct decisions as a fraction of all visible exposures. Timings include contention from training.',
              '', '| Model | Found | Right | Wrong | DA42 right | DA62 right | Slowest clip p95 |',
              '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for p in sorted(QUEUE.glob('LiveRate*.json')):
        m = read(p)['metrics']
        a = m['all']
        lines.append(f"| {p.stem[8:]} | {a['detection']:.1%} | {a['end_to_end']:.1%} | {a['wrong']:.1%} | "
                     f"{m['DA42']['end_to_end']:.1%} | {m['DA62']['end_to_end']:.1%} | {m['p95']:.1f} ms |")
    lines += ['','### Matched Diamond paint changes at stride 3','',
              'Switches only count frames with two accepted labels. Acceptance changes include losses and gains.',
              '','| Model | Treatment | Correct | Switches / paired | Acceptance changes |',
              '| --- | --- | ---: | ---: | ---: |']
    for p in sorted(QUEUE.glob('PaintCheck*.json')):
        for v,r in read(p)['metrics'].items():
            lines.append(f"| {p.stem[10:]} | {v} | {r['correct']}/{r['n']} | "
                         f"{r['switches']}/{r['paired']} | {r['decision_changes']} |")
    for p in sorted(QUEUE.glob('*.error')):
        lines.append(f'\n**Review {p.stem}.** {p.read_text(encoding="utf8")[:180]}')
    atomic(ROOT/'ACTIVITY.md','\n'.join(lines)+'\n')


def update(active,until):
    try:
        activity(active,until)
    except (OSError,ValueError) as e:
        print(now(),'status unavailable',e,flush=True)


def execute(key,cmd,until):
    flags = getattr(subprocess,'CREATE_NO_WINDOW',0)|getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0)
    env = dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    with (QUEUE/(key+'.log')).open('a',encoding='utf8') as log:
        with subprocess.Popen([sys.executable,'-u','-m','airwatch.'+cmd[0],*cmd[1:]],
                              stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                              env=env,creationflags=flags) as child:
            print(now(),key,'running',child.pid,flush=True)
            while child.poll() is None:
                update(key,until)
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
            if child.returncode:
                raise RuntimeError(f'Exit {child.returncode}. Inspect follow/{key}.log')
    m = metrics(ROOT/key,cmd[0]=='paint_replay')
    info = dict(args=cmd,metrics=m,completed=now().isoformat())
    atomic(QUEUE/(key+'.json'),json.dumps(info,allow_nan=False))
    print(now(),key,'done',flush=True)


def run(until):
    QUEUE.mkdir(exist_ok=True)
    with lock('follow.lock'):
        while now()<until:
            if shutil.disk_usage(ROOT).free<10*1024**3:
                raise RuntimeError('less than 10 GiB free')
            done = {p.stem for p in LOGS.glob('*.json')}
            for key,cmd in tasks(done):
                if any((QUEUE/(key+ext)).exists() for ext in ('.json','.error')):
                    continue
                try:
                    execute(key,cmd,until)
                except (OSError,ValueError,RuntimeError,KeyError) as exc:
                    atomic(QUEUE/(key+'.error'),str(exc))
                break
            else:
                update(None,until)
                time.sleep(5)
        update('finished',until)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<(a.until-now()).total_seconds()<=86400:
        p.error('provide a deadline with time zone within the next day')
    run(a.until)
