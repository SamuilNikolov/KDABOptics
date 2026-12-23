"""One bounded queue after the camera transfer. Keep all receipt sets disjoint."""
import argparse
from datetime import datetime
from pathlib import Path

from . import window_batch,runway_camera,closure_campaign
from .elevation_batch import sequential
from .weather_campaign import lock,now


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future deadline')
    with lock('paired-camera-studies.lock'):
        for name in ('Runway911','Closure909'):
            if any((root/f).exists() for f in (name,name.lower()+'.out',name.lower()+'.err')):
                raise FileExistsError(name)
        if not window_batch.batch(root,until):
            return False
        args = root/'Cadence836',
        return sequential(root,until,[('Runway911',1728,runway_camera.run,args),
                                      ('Closure909',288,closure_campaign.run,args)])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    print('Complete' if batch(a.root,a.until) else 'Checkpoint',now().isoformat(),flush=True)
