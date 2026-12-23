"""Prepare a source-bound analytical validation plan without drawing stations."""
import argparse
from dataclasses import asdict
from hashlib import sha256
import platform
import subprocess

import numpy as np

from .cadence_campaign import fingerprint
from .joint_change import CHANNELS,FLOOR,KEEP
from .pass_interventions import CASES
from .pass_measurements import ASPECT,DISTANCE,SPEED,MAX_DRAWS,PROFILES
from .pass_panels import ALPHA,PRIMARY,KEY_CASES,BASELINE
from .pass_schedule import DELAYS,REPEATS,tasks
from .phase_inputs import EYE
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier,write_once

PLAN = PROJECT/'docs'/'PASS_878.json'
NAMESPACE = 'KDAB-analytical-confirmation-878-v1'


def fingerprint_file(path):
    """Match tracked text on LF and CRLF checkouts. Binary asset bytes are exact."""
    if path.suffix in ('.py','.json','.md'):
        return sha256(path.read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    return digest(path)


def design(candidate):
    if candidate not in CHANNELS:
        raise ValueError('expected a development change candidate')
    entries = list(tasks())
    files = ('pass_protocol','pass_campaign','pass_report','check_pass','pass_assessment','pass_selection',
             'pass_validation','pass_interventions','pass_measurements','pass_schedule',
             'pass_panels','station_precision','analytic_pass','phase_inputs','joint_change',
             'dose_grid','dose_report','prior_scatter','step_evidence','local_replay',
             'reserve_protocol','weather_campaign','recordings','score')
    sources = set(fingerprint())|{'airwatch/'+name+'.py' for name in files}
    sources.update(('docs/INTEGRITY_VALIDATION.md','docs/metrics/joint_875/manifest.json',
                    'docs/metrics/joint_876/manifest.json'))
    code = {path:fingerprint_file(PROJECT/path) for path in sorted(sources)}
    return dict(experiment='pass878',split='prospective',namespace=NAMESPACE,code=code,
                software=dict(numpy=np.__version__,python=platform.python_version()),
                tasks=identifier(entries),stations=len(entries),repeats=REPEATS,
                strata={k:{n:list(bounds) for n,bounds in v.items()} for k,v in
                        dict(aspect=ASPECT,distance=DISTANCE,speed=SPEED).items()},
                max_draws=MAX_DRAWS,eye=EYE.tolist(),delays=list(DELAYS),
                profiles={k:asdict(v) for k,v in PROFILES.items()},cases=[list(c) for c in CASES],
                methods=[BASELINE,candidate],channel=list(CHANNELS[candidate]),floor=list(FLOOR),keep=KEEP,
                primary=[list(a) for a in PRIMARY],alpha=ALPHA,detail=[list(a) for a in KEY_CASES])


def require():
    plan = read(PLAN)
    if plan!=design(plan['methods'][1]):
        raise ValueError('frozen protocol or inputs have changed')
    rel = PLAN.relative_to(PROJECT).as_posix()
    recorded = subprocess.run(['git','show','HEAD:'+rel],cwd=PROJECT,
                              capture_output=True,check=True).stdout
    if recorded.replace(b'\r\n',b'\n')!=PLAN.read_bytes().replace(b'\r\n',b'\n'):
        raise ValueError('commit the exact prospective protocol before sampling')
    return plan


if __name__=='__main__':
    from .pass_selection import selection
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--candidate',choices=CHANNELS,required=True)
    a = p.parse_args()
    ranking = selection()
    if a.candidate!=ranking[0]['method']:
        p.error('the selected candidate must match the verified development ranking')
    plan = design(a.candidate)
    write_once(PLAN,plan)
    print('Prepared without sampling',identifier(plan))
