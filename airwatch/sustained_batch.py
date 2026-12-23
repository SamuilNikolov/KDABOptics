"""Schedule the paired sensitivity replay after all full-circuit controls."""
import argparse
from datetime import datetime,timedelta
from pathlib import Path
import time

from . import sustained_campaign
from .elevation_batch import ready, sequential
from .weather_campaign import lock, now


def complete(root):
    if not ready(root,'batch873'):
        return False
    if (not ready(root,'persistent873') or
            {p.name for p in (root/'Persistent873'/'jobs').glob('*.json')}!={f'{i:05d}.json' for i in range(1500)}):
        raise ValueError('incomplete study Persistent873')
    return True


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future time with timezone')
    with lock('sustained-batch.lock'):
        if any((root/f).exists() for f in ('sustained874.out','sustained874.err','Sustained874')):
            raise FileExistsError('Sustained874')
        print(now().isoformat(),'waiting for batch873',flush=True)
        limit = min(until,now()+timedelta(minutes=40))
        while not complete(root):
            if now()>=limit:
                return False
            time.sleep(5.)
        return sequential(root,until,[('Sustained874',5120,sustained_campaign.run,(root,))])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    print('Complete' if batch(a.root,a.until) else 'Checkpoint',now().isoformat(),flush=True)
