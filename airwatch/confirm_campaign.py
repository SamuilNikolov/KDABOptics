"""Run independent panels sequentially, with no sampling before protocol verification."""
import argparse
from datetime import datetime
from pathlib import Path

from flight import Fleet
from . import local_replay,confirm_measurements as sim
from .check_confirmation import JOBS
from .confirm_protocol import require
from .elevation_batch import sequential
from .weather_campaign import lock,now


def validator(mode,methods):
    if mode=='controls':
        return lambda s,r:sim.check_control(s,r,methods)
    if mode=='shifts':
        return lambda s,r:sim.check_shift(s,r,methods)
    raise ValueError('unexpected mode')


def run(mode,folder,until):
    plan = require(mode)
    fleet = Fleet()
    methods = tuple(plan['methods'])
    def evaluate(s):
        if mode=='controls':
            return sim.control(fleet,s,methods)
        return sim.station(fleet,s,methods,plan['namespace'],plan['split'])
    return local_replay.run(folder,until,plan,list(sim.tasks(mode)),evaluate,validator(mode,methods))


def batch(root,until):
    if until.tzinfo is None or until<=now():
        raise ValueError('expected a future cut-off')
    with lock('confirm-batch.lock'):
        return sequential(root,until,[('Confirm903',JOBS['controls'],run,('controls',)),
                                      ('Confirm904',JOBS['shifts'],run,('shifts',))])


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--mode',choices=('controls','shifts'))
    a = p.parse_args()
    if a.mode:
        run(a.mode,a.folder,a.until)
    else:
        print('Complete' if batch(a.folder,a.until) else 'Checkpoint',now().isoformat(),flush=True)
