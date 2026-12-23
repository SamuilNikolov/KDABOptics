"""Run one bounded replay lane after the earlier drift worker has completed."""
import argparse
from datetime import datetime, timedelta
from pathlib import Path
import time

from . import intermittent_campaign, span_component_campaign
from .elevation_batch import ready, sequential
from .weather_campaign import lock, now


def tasks(root):
    return [
        ('Intermittent862',1152,intermittent_campaign.run,(root,)),
        ('Components863',288,span_component_campaign.run,('cadence',root)),
        ('Components864',960,span_component_campaign.run,('native',root)),
    ]


def check(root):
    if not ready(root,'ramp860'):
        return False
    files = {p.name for p in (root/'Ramp860'/'jobs').glob('*.json')}
    if files!={f'{i:05d}.json' for i in range(800)}:
        raise ValueError('unexpected drift inventory')
    return True


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected future deadline with timezone')
    with lock('component-batch.lock'):
        studies = tasks(root)
        for name,*_ in studies:
            if any((root/(name+ext)).exists() for ext in ('','.out','.err')):
                raise FileExistsError(name)
        limit = min(until,now()+timedelta(minutes=25))
        print(now().isoformat(),'waiting for Ramp860',flush=True)
        while not check(root):
            if now()>=limit:
                return False
            time.sleep(5.)
        return sequential(root,until,studies)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    print('Complete' if batch(a.root,a.until) else 'Checkpoint',now().isoformat(),flush=True)
