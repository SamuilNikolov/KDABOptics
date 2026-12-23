"""Freeze the development choice and both new analytical schedules before drawing."""
import argparse
import platform
import subprocess

import numpy as np

from . import gate_controls,gate_trials,confirm_measurements as sim
from .check_confirmation import PLAN,JOBS
from .gate_selection import selection
from .pass_protocol import fingerprint_file
from .recordings import read
from .release_precision import PRIMARY,TAIL
from .reserve_protocol import PROJECT,identifier,write_once

TAG = 'KDAB-release-confirmation-903-904-v1'


def design():
    winner = selection()[0]
    chosen = winner['method']
    prior = gate_trials.design()
    sources = set(prior['code'])
    modules = ('confirm_protocol','confirm_measurements','confirm_campaign','confirm_report',
               'release_precision','check_confirmation','check_archive','check_delivery','check_block',
               'check_transition','check_gate','gate_report','gate_selection','transition_report',
               'elevation_batch')
    sources.update('airwatch/'+k+'.py' for k in modules)
    sources.update(('docs/RELEASE_CONFIRMATION.md','docs/RELEASE_GATE.md',
                    'docs/metrics/gate_901/manifest.json','docs/metrics/gate_902/manifest.json'))
    code = {p:fingerprint_file(PROJECT/p) for p in sorted(sources)}
    schedules = {}
    for mode,n in JOBS.items():
        jobs = list(sim.tasks(mode))
        if len(jobs)!=n or len(set(map(identifier,jobs)))!=n:
            raise ValueError('duplicate or incomplete schedule')
        schedules[mode] = dict(count=n,hash=identifier(jobs))
    return dict(experiment='confirm903_904',split='prospective',namespace=TAG,code=code,
                software=dict(numpy=np.__version__,python=platform.python_version()),
                winner=winner,methods=['angle60',chosen.split('_')[0],chosen],
                settings=prior['profiles'],cases=prior['cases'],delays=prior['delays'],
                controls=list(gate_controls.PROFILES),schedules=schedules,first=sim.FIRST,
                control_start=sim.CONTROL_START,control_repeats=sim.CONTROL_REPEATS,
                repeats=sim.REPEATS,primary=[list(x) for x in PRIMARY],tail=TAIL)


def committed(plan,include_plan):
    paths = list(plan['code'])
    if include_plan:
        paths.append(PLAN.relative_to(PROJECT).as_posix())
    for folder in ('gate_901','gate_902'):
        paths.extend(p.relative_to(PROJECT).as_posix() for p in (PLAN.parent/'metrics'/folder).glob('*.csv'))
    for args in (['ls-files','--error-unmatch'],['diff','--quiet','HEAD']):
        proc = subprocess.run(['git',*args,'--',*paths],cwd=PROJECT,capture_output=True)
        if proc.returncode:
            raise ValueError('commit the exact protocol, inputs and code before sampling')


def require(mode):
    if mode not in JOBS:
        raise ValueError('unexpected mode')
    plan = read(PLAN)
    if plan!=design():
        raise ValueError('changed prospective design')
    committed(plan,True)
    return dict(plan,mode=mode)


def freeze():
    plan = design()
    committed(plan,False)
    write_once(PLAN,plan)
    print('Prepared without sampling',identifier(plan),plan['winner'])


if __name__=='__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    freeze()
