"""Run bounded development controls and shifts after synthetic link replay."""
import argparse
from datetime import datetime
from pathlib import Path
import time

from . import gate_controls,gate_trials
from .elevation_batch import ready,sequential
from .weather_campaign import lock,now


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future cut-off')
    with lock('gate-batch.lock'):
        for name in ('Gate901','Gate902'):
            for suffix in ('','.out','.err'):
                if (root/(name+suffix)).exists():
                    raise FileExistsError(name)
        print(now().isoformat(),'waiting for batch900',flush=True)
        while not ready(root,'batch900'):
            if now()>=until:
                return False
            time.sleep(5.)
        if not ready(root,'Historical900') or len(list((root/'Historical900/jobs').glob('*.json')))!=864:
            raise ValueError('incomplete prior study')
        return sequential(root,until,[('Gate901',3000,gate_controls.run,()),
                                      ('Gate902',680,gate_trials.run,())])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    print('Complete' if batch(a.root,a.until) else 'Checkpoint',now().isoformat(),flush=True)
