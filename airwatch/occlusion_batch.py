"""Continue after integration and camera layout measurements without sharing a CPU worker."""
import argparse
from datetime import datetime,timedelta
from pathlib import Path
import time

from . import occlusion_controls,occlusion_recorded
from .elevation_batch import ready,sequential
from .weather_campaign import lock,now


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future cutoff')
    jobs = [('Occlusion884',800,occlusion_controls.run,()),
            ('Occlusion885',1152,occlusion_recorded.run,(root/'Cadence836',))]
    with lock('occlusion-batch.lock'):
        for name,*_ in jobs:
            for suffix in ('','.out','.err'):
                if (root/(name+suffix)).exists():
                    raise FileExistsError(name)
        limit = min(now()+timedelta(hours=3),until)
        print(now().isoformat(),'waiting for batch880',flush=True)
        while not ready(root,'batch880'):
            if now()>=limit:
                return False
            time.sleep(10.)
        for name,n in [('Chord880',288),('Parallax881',320),('Parallax882',864)]:
            if not ready(root,name.lower()) or {p.name for p in (root/name/'jobs').glob('*.json')}!={
                    f'{i:05d}.json' for i in range(n)}:
                raise ValueError('incomplete study '+name)
        return sequential(root,until,jobs)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    print('Complete' if batch(a.root,a.until) else 'Checkpoint',now().isoformat(),flush=True)
