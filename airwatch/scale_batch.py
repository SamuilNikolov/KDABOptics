"""Schedule scale-transition experiments behind both first-alert studies."""
import argparse
from datetime import datetime
from pathlib import Path
import time

from . import scale_controls,scale_trials
from .elevation_batch import ready,sequential
from .weather_campaign import lock,now


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future cut-off')
    with lock('scale-batch.lock'):
        for name in ('Scale897','Scale898'):
            for suffix in ('','.out','.err'):
                if (root/(name+suffix)).exists():
                    raise FileExistsError(name)
        print(now().isoformat(),'waiting for batch895',flush=True)
        while not ready(root,'batch895'):
            if now()>=until:
                return False
            time.sleep(5.)
        for name,n in [('Refit895',680),('Refit896',1440)]:
            folder = root/name
            if not ready(root,name) or len(list((folder/'jobs').glob('*.json')))!=n:
                raise ValueError('incomplete earlier study')
        return sequential(root,until,[('Scale897',1980,scale_controls.run,()),
                                      ('Scale898',680,scale_trials.run,())])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    print('Complete' if batch(a.root,a.until) else 'Checkpoint',now().isoformat(),flush=True)
