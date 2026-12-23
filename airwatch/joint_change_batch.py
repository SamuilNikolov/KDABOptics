"""Queue two bounded, sequential change studies behind the sensitivity replay."""
import argparse
from datetime import datetime,timedelta
from pathlib import Path
import time

from . import joint_controls,joint_sensitivity
from .elevation_batch import ready,sequential
from .weather_campaign import lock,now


def complete(root):
    if not ready(root,'batch874'):
        return False
    for name,count in [('Persistent873',1500),('Sustained874',5120)]:
        files = {p.name for p in (root/name/'jobs').glob('*.json')}
        if not ready(root,name.lower()) or files!={f'{j:05d}.json' for j in range(count)}:
            raise ValueError('incomplete study '+name)
    return True


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future deadline with timezone')
    with lock('joint-change-batch.lock'):
        jobs = [('Joint875',1500,joint_controls.run,(root,)),
                ('Joint876',5120,joint_sensitivity.run,(root,))]
        for name,_,_,_ in jobs:
            if any((root/(name+suffix)).exists() for suffix in ('','.out','.err')):
                raise FileExistsError(name)
        print(now().isoformat(),'waiting for batch874',flush=True)
        limit = min(until,now()+timedelta(minutes=75))
        while not complete(root):
            if now()>=limit:
                return False
            time.sleep(8.)
        return sequential(root,until,jobs)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    print('Complete' if batch(a.root,a.until) else 'Checkpoint',now().isoformat(),flush=True)
