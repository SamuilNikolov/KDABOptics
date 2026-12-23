"""Queue camera transfer after both confirmation panels without accessing their outcomes."""
import argparse
from datetime import datetime
from pathlib import Path
import time

from . import gate_camera
from .elevation_batch import ready,sequential
from .weather_campaign import lock,now


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future cut-off')
    with lock('camera-transfer.lock'):
        for suffix in ('','.out','.err'):
            if (root/('Camera905'+suffix)).exists():
                raise FileExistsError('Camera905')
        print(now().isoformat(),'waiting for batch903',flush=True)
        while not ready(root,'batch903'):
            if now()>=until:
                return False
            time.sleep(5.)
        for name,n in [('Confirm903',4500),('Confirm904',3220)]:
            if not ready(root,name) or len(list((root/name/'jobs').glob('*.json')))!=n:
                raise ValueError('incomplete confirmation panel')
        return sequential(root,until,[('Camera905',1728,gate_camera.run,(root/'Cadence836',))])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    print('Complete' if batch(a.root,a.until) else 'Checkpoint',now().isoformat(),flush=True)
