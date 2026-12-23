"""Run the first block sensitivity study after verifying all unchanged controls."""
import argparse
from datetime import datetime
from pathlib import Path
import time

from . import block_controls,block_trials,local_replay
from .elevation_batch import ready,sequential
from .recordings import read
from .weather_campaign import lock,now


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future deadline')
    with lock('block-batch.lock'):
        print(now().isoformat(),'waiting for Block889',flush=True)
        while not ready(root,'Block889'):
            if now()>=until:
                return False
            time.sleep(5.)
        folder = root/'Block889'
        plan,tasks = block_controls.design()
        if plan!=read(folder/'plan.json') or sum(1 for _ in local_replay.collect(
                folder,tasks,block_controls.validate))!=1800:
            raise ValueError('changed control inputs or incomplete controls')
        return sequential(root,until,[('Block890',680,block_trials.run,())])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--until',type=datetime.fromisoformat,required=True)
    args = parser.parse_args()
    print('Complete' if batch(args.root,args.until) else 'Checkpoint',now().isoformat(),flush=True)
