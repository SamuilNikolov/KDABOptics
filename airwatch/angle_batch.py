"""Run the station companion only after all Angle887 receipts have been checked."""
import argparse
from datetime import datetime
from pathlib import Path
import time

from . import angle_controls,angle_sensitivity,local_replay
from .elevation_batch import ready,sequential
from .recordings import read
from .weather_campaign import lock,now


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future deadline')
    with lock('angle-batch.lock'):
        print(now().isoformat(),'waiting for Angle887',flush=True)
        while not ready(root,'Angle887'):
            if now()>=until:
                return False
            time.sleep(5.)
        folder = root/'Angle887'
        plan,tasks = angle_controls.design()
        if plan!=read(folder/'plan.json') or sum(1 for _ in local_replay.collect(
                folder,tasks,angle_controls.validate))!=1440:
            raise ValueError('changed control inputs or incomplete controls')
        return sequential(root,until,[('Angle888',680,angle_sensitivity.run,())])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--until',type=datetime.fromisoformat,required=True)
    args = parser.parse_args()
    print('Complete' if batch(args.root,args.until) else 'Checkpoint',now().isoformat(),flush=True)
