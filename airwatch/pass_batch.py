"""Run only committed validation plans, after recorded development work has closed."""
import argparse
from datetime import datetime,timedelta
from pathlib import Path
import time

from . import exposure_campaign,pass_campaign
from .elevation_batch import ready,sequential
from .weather_campaign import lock,now


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future deadline with timezone')
    with lock('prospective-pass-batch.lock'):
        # Both plans must already be committed, even if the queue is busy.
        exposure_campaign.require()
        jobs = [('Pass878',680,pass_campaign.run,()),
                ('Exposure879',1700,exposure_campaign.run,())]
        for name,_,_,_ in jobs:
            if any((root/(name+suffix)).exists() for suffix in ('','.out','.err')):
                raise FileExistsError(name)
        print(now().isoformat(),'waiting for batch877',flush=True)
        limit = min(until,now()+timedelta(minutes=110))
        while not ready(root,'batch877'):
            if now()>=limit:
                return False
            time.sleep(10.)
        files = {p.name for p in (root/'Recorded877'/'jobs').glob('*.json')}
        if not ready(root,'recorded877') or files!={f'{i:05d}.json' for i in range(1152)}:
            raise ValueError('missing recorded trial')
        return sequential(root,until,jobs)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    print('Complete' if batch(a.root,a.until) else 'Checkpoint',now().isoformat(),flush=True)
