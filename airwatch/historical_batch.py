"""Run historical optical comparison after the scale-transition trials."""
import argparse
from datetime import datetime
from pathlib import Path
import time

from . import historical_trials
from .elevation_batch import ready,sequential
from .weather_campaign import lock,now


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future cut-off')
    with lock('historical-batch.lock'):
        if any((root/('Historical900'+x)).exists() for x in ('','.out','.err')):
            raise FileExistsError('Historical900')
        print(now().isoformat(),'waiting for batch897',flush=True)
        while not ready(root,'batch897'):
            if now()>=until:
                return False
            time.sleep(5.)
        for name,n in [('Scale897',1980),('Scale898',680)]:
            if not ready(root,name) or len(list((root/name/'jobs').glob('*.json')))!=n:
                raise ValueError('incomplete previous study')
        return sequential(root,until,[('Historical900',864,historical_trials.run,
                                       (root/'Cadence836',root/'Block891'))])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    print('Complete' if batch(a.root,a.until) else 'Checkpoint',now().isoformat(),flush=True)
