"""Run the clock-window camera study only after the release camera comparison has closed."""
import argparse
from datetime import datetime
from pathlib import Path
import time

from . import window_camera
from .elevation_batch import ready,sequential
from .weather_campaign import lock,now


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future cut-off')
    with lock('clock-window.lock'):
        for name in ('Window908','window908.out','window908.err'):
            if (root/name).exists():
                raise FileExistsError(name)
        print(now().isoformat(),'waiting for batch905',flush=True)
        while not ready(root,'batch905'):
            if now()>=until:
                return False
            time.sleep(5.)
        for name in ('Sight906','Camera905'):
            if not ready(root,name.lower()) or len(list((root/name/'jobs').glob('*.json')))!=1728:
                raise ValueError('incomplete camera panel')
        return sequential(root,until,[('Window908',1728,window_camera.run,(root/'Cadence836',))])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    print('Complete' if batch(a.root,a.until) else 'Checkpoint',now().isoformat(),flush=True)
