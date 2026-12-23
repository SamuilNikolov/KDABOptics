"""Bounded paired analytical validation. Requires the exact committed protocol."""
import argparse
from datetime import datetime
from pathlib import Path

from flight import Fleet
from . import local_replay
from .pass_protocol import require
from .pass_schedule import block,prepare,tasks,validate


def run(folder,until):
    plan = require()
    fleet = Fleet()
    methods = tuple(plan['methods'])
    def station(spec):
        meta,scenes = prepare(fleet,spec,plan['namespace'],plan['split'])
        return block(spec,meta,scenes,methods)
    return local_replay.run(folder,until,plan,list(tasks()),station,lambda s,r:validate(s,r,methods))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.folder,a.until)
