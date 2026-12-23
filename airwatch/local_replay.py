"""Single-lane, bounded local replay with deterministic tasks and checked receipts."""
import json
import os
from pathlib import Path
import shutil
from time import perf_counter

from .cadence_campaign import utc
from .recordings import read
from .reserve_protocol import identifier,write_once
from .weather_campaign import lock,publish


def task_keys(plan,tasks):
    tag = identifier(plan)
    seen = set()
    for i,spec in enumerate(tasks):
        key = dict(plan=tag,spec=spec)
        marker = identifier(key)
        if marker in seen:
            raise ValueError('duplicate task')
        seen.add(marker)
        yield f'{i:05d}.json',key


def verify(obj,key,validate):
    # JSON equivalence permits a tuple in the current task schedule and a
    # list in the saved file, but distinguishes integral and decimal values.
    if identifier(obj['key'])!=identifier(key) or obj['hash']!=identifier(obj['rows']):
        raise ValueError('changed task or result')
    validate(key['spec'],obj['rows'])
    return obj['rows']


def inventory(folder,keys,partial):
    actual = {p.name for p in (folder/'jobs').glob('*.json')}
    expected = {name for name,_ in (keys[:len(actual)] if partial else keys)}
    if actual!=expected:
        raise ValueError('incomplete or unexpected job inventory')
    return len(actual)


def collect(folder,tasks,validate,partial=False):
    plan = read(folder/'plan.json')
    keys = list(task_keys(plan,tasks))
    n = inventory(folder,keys,partial)
    for name,key in keys[:n]:
        yield key['spec'],verify(read(folder/'jobs'/name),key,validate)


def run(folder,until,plan,tasks,evaluate,validate):
    """Stop between bounded jobs. Keep a safety margin for the final job."""
    if until.tzinfo is None or utc()>=until:
        raise ValueError('expected a future deadline with timezone')
    keys = list(task_keys(plan,tasks))
    if not keys:
        raise ValueError('no tasks')
    with lock('cadence.lock'):
        jobs = Path(folder)/'jobs'
        jobs.mkdir(parents=True,exist_ok=True)
        n = inventory(folder,keys,True)
        path = folder/'plan.json'
        if not path.exists() and not n:
            write_once(path,plan)
        if identifier(read(path))!=identifier(plan):
            raise ValueError('plan changed, use a new folder')
        for i,(name,key) in enumerate(keys):
            now = utc()
            if now>=until:
                print('Time limit',now,flush=True)
                return False
            target = jobs/name
            if i<n:
                verify(read(target),key,validate)
                continue
            if shutil.disk_usage(folder).free<5*1024**3:
                raise RuntimeError('insufficient unused storage')
            start = perf_counter()
            rows = evaluate(key['spec'])
            obj = dict(key=key,rows=rows,hash=identifier(rows),utc=utc().isoformat(),
                       seconds=perf_counter()-start,pid=os.getpid())
            validate(key['spec'],rows)
            tmp = target.with_suffix('.tmp')
            tmp.write_text(json.dumps(obj,allow_nan=False,separators=(',',':')),encoding='utf8')
            publish(tmp,target)
            print(obj['utc'],i,key['spec'],round(obj['seconds'],3),flush=True)
        print('Complete',utc(),flush=True)
        return True
