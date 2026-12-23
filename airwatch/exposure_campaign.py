"""Freeze or run fresh long controls paired to the chosen analytical candidate."""
import argparse
from datetime import datetime
from pathlib import Path

from flight import Fleet
from . import local_replay,pass_protocol
from .control_exposure import REPEATS,SETTINGS,evaluate,tasks,validate
from .recordings import read
from .reserve_protocol import PROJECT,identifier,write_once

PLAN = PROJECT/'docs'/'EXPOSURE_879.json'


def design(pass_plan):
    files = ('control_exposure','joint_controls','gap_evidence','exposure_campaign',
             'exposure_report','check_exposure')
    code = {f:pass_protocol.fingerprint_file(PROJECT/'airwatch'/(f+'.py')) for f in files}
    return dict(experiment='exposure879',split='prospective',prior=identifier(pass_plan),
                methods=pass_plan['methods'],repeats=REPEATS,settings=[list(v) for v in SETTINGS],
                tasks=identifier(list(tasks())),namespace='KDAB-exposure-879-v1',code=code)


def require():
    import subprocess
    plan = read(PLAN)
    if plan!=design(pass_protocol.require()):
        raise ValueError('long control methods or source changed')
    rel = PLAN.relative_to(PROJECT).as_posix()
    source = subprocess.run(['git','show','HEAD:'+rel],cwd=PROJECT,check=True,capture_output=True)
    if source.stdout.replace(b'\r\n',b'\n')!=PLAN.read_bytes().replace(b'\r\n',b'\n'):
        raise ValueError('commit the exact exposure protocol before sampling')
    return plan


def check(fleet,methods):
    return lambda s,r:validate(s,r,methods,fleet.info[s['actor']]['period'])


def run(folder,until):
    plan = require()
    fleet = Fleet()
    methods = plan['methods']
    return local_replay.run(folder,until,plan,list(tasks()),
        lambda s:evaluate(fleet,s,methods,plan['namespace']),check(fleet,methods))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prepare',action='store_true')
    p.add_argument('--folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    a = p.parse_args()
    if a.prepare:
        if a.folder or a.until:
            p.error('prepare without run arguments')
        plan = design(pass_protocol.require())
        write_once(PLAN,plan)
        print('Prepared without sampling',identifier(plan))
    else:
        if not a.folder or not a.until:
            p.error('expected --folder and --until')
        run(a.folder,a.until)
