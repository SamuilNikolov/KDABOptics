"""Start the paired image replay after the joint analytical trials have closed."""
import argparse
from datetime import datetime,timedelta
from pathlib import Path
import time

from . import change_recorded_campaign
from .elevation_batch import ready,sequential
from .weather_campaign import lock,now


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future deadline with timezone')
    with lock('recorded-change-batch.lock'):
        if any((root/f).exists() for f in ('Recorded877','recorded877.out','recorded877.err')):
            raise FileExistsError('Recorded877')
        print(now().isoformat(),'waiting for batch875',flush=True)
        limit = min(until,now()+timedelta(minutes=95))
        while not ready(root,'batch875'):
            if now()>=limit:
                return False
            time.sleep(10.)
        for name,n in [('Joint875',1500),('Joint876',5120)]:
            files = {p.name for p in (root/name/'jobs').glob('*.json')}
            if not ready(root,name.lower()) or files!={f'{i:05d}.json' for i in range(n)}:
                raise ValueError('incomplete study '+name)
        return sequential(root,until,[('Recorded877',1152,change_recorded_campaign.run,(root,))])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    print('Complete' if batch(a.root,a.until) else 'Checkpoint',now().isoformat(),flush=True)
