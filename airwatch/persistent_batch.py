"""Start the sustained directional replay only after the recorded link study."""
import argparse
from datetime import datetime,timedelta
from pathlib import Path
import time

from . import persistent_campaign
from .elevation_batch import ready, sequential
from .weather_campaign import lock, now


def complete(root):
    if not ready(root,'batch872'):
        return False
    if (not ready(root,'anchor872') or
            {p.name for p in (root/'Anchor872'/'jobs').glob('*.json')}!={f'{i:05d}.json' for i in range(1152)}):
        raise ValueError('incomplete study Anchor872')
    return True


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future time with timezone')
    with lock('persistent-batch.lock'):
        if any((root/f).exists() for f in ('persistent873.out','persistent873.err','Persistent873')):
            raise FileExistsError('Persistent873')
        print(now().isoformat(),'waiting for batch872',flush=True)
        limit = min(until,now()+timedelta(minutes=30))
        while not complete(root):
            if now()>=limit:
                return False
            time.sleep(5.)
        return sequential(root,until,[('Persistent873',1500,persistent_campaign.run,(root,))])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    print('Complete' if batch(a.root,a.until) else 'Checkpoint',now().isoformat(),flush=True)
