"""Freeze or run Motion917, using the exclusive analytical worker lane."""
import argparse
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
import platform
import subprocess

import numpy as np
from flight import Fleet
from . import gate_trials,local_replay,motion_transfer as sim
from .check_motion_transfer import PLAN,TAIL,read
from .pass_protocol import fingerprint_file
from .reserve_protocol import PROJECT,identifier,write_once


def design():
    jobs = list(sim.tasks())
    if len(jobs)!=1440 or len(set(map(identifier,jobs)))!=1440:
        raise ValueError('invalid schedule')
    modules = ('motion_transfer','motion_protocol','motion_transfer_report','check_motion_transfer',
               'step_report','check_archive','motion_noise','noise_fit','step_precision',
               'pass_report','pass_schedule','pass_interventions','pass_measurements','release_precision',
               'release_gate','adaptive_contrast','onset_refit','local_replay','pass_protocol')
    sources = set(gate_trials.design()['code'])
    sources.update('airwatch/'+k+'.py' for k in modules)
    sources.update(('docs/MOTION_TRANSFER.md','docs/MOTION_NOISE.md','docs/metrics/motion_916/manifest.json'))
    code = {k:fingerprint_file(PROJECT/k) for k in sorted(sources)}
    return dict(experiment='motion917',split='prospective',namespace=sim.TAG,
                software=dict(numpy=np.__version__,python=platform.python_version()),code=code,
                first=sim.FIRST,repeats=sim.REPEATS,tasks=identifier(jobs),stations=len(jobs),
                profiles={k:asdict(v) for k,v in sim.PROFILES.items()},replacement_m=sim.REPLACEMENT,
                policy=sim.POLICY,methods=list(sim.METHODS),cases=list(map(list,sim.CASES)),
                delays=list(sim.schedule.DELAYS),primary=list(map(list,sim.PRIMARY)),tail=TAIL)


def committed(plan,include_plan):
    files = list(plan['code'])
    if include_plan:
        files.append(PLAN.relative_to(PROJECT).as_posix())
    for cmd in (['ls-files','--error-unmatch'],['diff','--quiet','HEAD']):
        if subprocess.run(['git',*cmd,'--',*files],cwd=PROJECT,capture_output=True).returncode:
            raise ValueError('uncommitted source material')


def require():
    plan = read(PLAN)
    if plan!=design():
        raise ValueError('frozen sources, versions or schedule changed')
    committed(plan,True)
    return plan


def run(folder,until):
    plan = require()
    fleet = Fleet()
    def measure(s):
        return sim.station(fleet,s,plan['namespace'],plan['split'])
    return local_replay.run(folder,until,plan,list(sim.tasks()),measure,sim.validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument('--freeze',action='store_true')
    group.add_argument('--check',action='store_true')
    group.add_argument('--run',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    a = p.parse_args()
    if bool(a.run)!=bool(a.until):
        p.error('provide --run and --until together')
    if a.freeze:
        plan = design()
        committed(plan,False)
        write_once(PLAN,plan)
        print('Prepared without sampling',identifier(plan))
    elif a.check:
        print('Verified before sampling',identifier(require()))
    else:
        print('Complete' if run(a.run,a.until) else 'Checkpoint')
