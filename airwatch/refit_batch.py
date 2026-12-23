"""Sequential bounded local refits after both adaptive development jobs finish."""
import argparse
from datetime import datetime
from pathlib import Path
import time

from . import adaptive_trials,refit_trials,refit_camera
from .elevation_batch import ready,sequential
from .recordings import read
from .weather_campaign import lock,now


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future cut-off')
    with lock('refit-batch.lock'):
        for name in ('Refit895','Refit896'):
            for suffix in ('','.out','.err'):
                if (root/(name+suffix)).exists():
                    raise FileExistsError(name)
        print(now().isoformat(),'waiting for batch892',flush=True)
        while not ready(root,'batch892'):
            if now()>=until:
                return False
            time.sleep(5.)
        for name,n in [('Adaptive892',2250),('Adaptive893',680)]:
            folder = root/name
            if not ready(root,name) or len(list((folder/'jobs').glob('*.json')))!=n:
                raise ValueError('incomplete earlier study')
        if adaptive_trials.design()!=read(root/'Adaptive893'/'plan.json'):
            raise ValueError('changed station definitions')
        return sequential(root,until,[('Refit895',680,refit_trials.run,()),
                                      ('Refit896',1440,refit_camera.run,(root/'Cadence836',root/'Block891'))])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    print('Complete' if batch(a.root,a.until) else 'Checkpoint',now().isoformat(),flush=True)
