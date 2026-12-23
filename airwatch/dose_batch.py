"""Run two bounded local studies in one lane following the native component trial."""
import argparse
from datetime import datetime,timedelta
from pathlib import Path
import time

from . import dose_campaign, motion_clock_campaign
from .elevation_batch import ready,sequential
from .weather_campaign import lock,now


def complete(root):
    if not ready(root,'batch862'):
        return False
    for name,n in [('Intermittent862',1152),('Components863',288),('Components864',960)]:
        if (not ready(root,name.lower()) or
                {p.name for p in (root/name/'jobs').glob('*.json')}!={f'{i:05d}.json' for i in range(n)}):
            raise ValueError('incomplete prior study '+name)
    return True


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected future deadline with timezone')
    studies = [('Dose866',3200,dose_campaign.run,()),
               ('MotionClock867',320,motion_clock_campaign.run,(root,))]
    with lock('dose-batch.lock'):
        for name,*_ in studies:
            if any((root/(name.lower()+ext)).exists() for ext in ('.out','.err')) or (root/name).exists():
                raise FileExistsError(name)
        print(now().isoformat(),'waiting for batch862',flush=True)
        limit = min(until,now()+timedelta(minutes=25))
        while not complete(root):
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
