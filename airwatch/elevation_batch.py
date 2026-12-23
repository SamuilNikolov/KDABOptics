"""Run the four local follow-up studies sequentially after the Startup853 control."""
import argparse
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
import time
import traceback

from . import direction_campaign, elevation_campaign, recorded_startup_campaign, startup_report
from .weather_campaign import lock, now


def ready(root):
    out, err = (root/('startup853.'+suffix) for suffix in ('out','err'))
    if err.stat().st_size:
        raise RuntimeError('inspect startup853.err')
    with out.open('rb') as f:
        f.seek(max(0, out.stat().st_size-512))
        recent = f.read().splitlines()
    if recent and recent[-1].startswith(b'Time limit'):
        raise RuntimeError('incomplete control')
    return bool(recent and recent[-1].startswith(b'Complete '))


def studies(root):
    inputs = root/'Cadence836'
    return [
        ('RecordedStartup854',288,recorded_startup_campaign.run,(inputs,root/'RecordedRegion848')),
        ('Direction855',288,direction_campaign.run,(inputs,root/'Rates842',root/'Joint849')),
        ('Elevation856',320,elevation_campaign.run,('analytical',root)),
        ('Elevation857',288,elevation_campaign.run,('recorded',root)),
    ]


def sequential(root, until, tasks):
    for name, jobs, run, args in tasks:
        if now() >= until:
            return False
        folder = root/name
        if folder.exists():
            raise FileExistsError(folder)
        print(now().isoformat(), 'starting', name, flush=True)
        with (root/(name.lower()+'.out')).open('x',encoding='utf8') as out, \
             (root/(name.lower()+'.err')).open('x',encoding='utf8') as err:
            with redirect_stdout(out), redirect_stderr(err):
                try:
                    if not run(*args,folder,until):
                        return False
                    if len(list((folder/'jobs').glob('*.json'))) != jobs:
                        raise RuntimeError('incomplete job inventory')
                except Exception:
                    traceback.print_exc(file=err)
                    raise
            if err.tell():
                raise RuntimeError('inspect study stderr')
        print(now().isoformat(), 'finished', name, jobs, flush=True)
    return True


def batch(root, until):
    if until.tzinfo is None or until <= now():
        raise ValueError('provide a future deadline with timezone')
    with lock('elevation-batch.lock'):
        limit = min(until, now()+timedelta(minutes=15))
        print(now().isoformat(), 'waiting for control receipts', flush=True)
        while not ready(root):
            if now() >= limit:
                return False
            time.sleep(4.)
        if sum(1 for _ in startup_report.collect(root/'Startup853')) != 6300:
            raise ValueError('expected all 900 control jobs and seven policies')
        return sequential(root, until, studies(root))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    print('Complete' if batch(a.root,a.until) else 'Checkpoint',now().isoformat(),flush=True)
