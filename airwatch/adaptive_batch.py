"""Sequential local trials after all image replay receipts pass the inventory check."""
import argparse
from datetime import datetime
from pathlib import Path
import time

from . import adaptive_controls,adaptive_trials,block_camera,local_replay
from .elevation_batch import ready,sequential
from .recordings import read
from .weather_campaign import lock,now


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future cut-off')
    with lock('adaptive-batch.lock'):
        for name in ('Adaptive892','Adaptive893'):
            for suffix in ('','.out','.err'):
                if (root/(name+suffix)).exists():
                    raise FileExistsError(name)
        print(now().isoformat(),'waiting for Block891',flush=True)
        while not ready(root,'Block891'):
            if now()>=until:
                return False
            time.sleep(5.)
        folder = root/'Block891'
        plan,tasks = block_camera.design(root/'Cadence836')
        if plan!=read(folder/'plan.json') or sum(1 for _ in local_replay.collect(
                folder,tasks,block_camera.validate))!=1440:
            raise ValueError('changed source or incomplete image controls')
        return sequential(root,until,[('Adaptive892',2250,adaptive_controls.run,()),
                                      ('Adaptive893',680,adaptive_trials.run,())])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--until',type=datetime.fromisoformat,required=True)
    args = parser.parse_args()
    print('Complete' if batch(args.root,args.until) else 'Checkpoint',now().isoformat(),flush=True)
