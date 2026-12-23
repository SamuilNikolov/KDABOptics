"""Matched position and velocity comparisons anchored to verified single-field receipts."""
import argparse
from datetime import datetime
from itertools import product
from pathlib import Path

from flight import Fleet
from . import local_replay,rate_campaign
from .joint_motion import POSITIONS,THRESHOLD,VELOCITIES,WINDOW,block
from .rate_trial import SCALES
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier
from .step_replay import verified_clip


def design(source,reference):
    plan = read(reference/'plan.json')
    if plan!=rate_campaign.protocol(source,12):
        raise ValueError('expected original velocity campaign')
    controls = {}
    for spec,rows in local_replay.collect(reference,rate_campaign.schedule(plan),rate_campaign.validate):
        if spec['noise']:
            controls[spec['seed'],spec['clip']] = [dict(r,position='noisy') for r in rows
                if r['case'] in VELOCITIES and r['window_s']==WINDOW and r['threshold_mps']==THRESHOLD]
    if len(controls)!=288:
        raise ValueError('incomplete baseline')
    tasks = [dict(seed=seed,clip=clip) for seed,clip in controls]
    code = {k:digest(PROJECT/'airwatch'/(k+'.py')) for k in ('joint_motion','joint_campaign')}
    config = dict(experiment='joint849',split='development',source=plan['source'],clips=plan['clips'],
                  hz=plan['hz'],baseline=identifier(plan),controls=identifier(list(controls.values())),
                  code=code,repeats=12,positions=list(POSITIONS),velocities=list(VELOCITIES),
                  threshold=THRESHOLD,window=WINDOW,scales=list(SCALES))
    return config,tasks,controls


def validate(spec,rows,controls):
    if [(r['position'],r['case'],r['scale']) for r in rows]!=list(product(POSITIONS,VELOCITIES,SCALES)):
        raise ValueError('unexpected combination')
    if [r for r in rows if r['position']=='noisy']!=controls[spec['seed'],spec['clip']]:
        raise ValueError('velocity-only baseline differs')
    exposures = {}
    for r in rows:
        counts = [r[k] for k in ('verified','unverified','late','withheld')]
        support = (counts,r['votes'],r['settled_votes'],r['early'],r['pending_early'],r['status'])
        key = r['position'],r['scale']
        if (r['window_s']!=WINDOW or r['threshold_mps']!=THRESHOLD or r['opportunities']!=45
                or sum(counts)!=45 or min(counts)<0 or sum(r['status'].values())!=45
                or support!=exposures.setdefault(key,support)
                or not 0<=r['settled_votes']<=r['votes']<=r['verified']):
            raise ValueError('changed measurement opportunity')
        a,b,c = r['first_s'],r['verified_s'],r['settled_s']
        if (a is not None and not .5-1.e-6<=a<9.
                or b is not None and (b!=a or not r['votes'])
                or c is not None and (not r['settled_votes'] or a is None or not a<=c<9.)
                or r['first_unverified']!=(a is not None and b is None)):
            raise ValueError('invalid response')
        if r['verified']:
            if (not 0<=r['error_p50']<=r['error_p95']<float('inf')
                    or r['case']=='nominal' and r['expected_p50']!=0.):
                raise ValueError('invalid velocity measurement')
        elif r['error_p50'] is not None or r['error_p95'] is not None:
            raise ValueError('measurement without support')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('reference',type=Path)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--until',required=True,type=datetime.fromisoformat)
    args = parser.parse_args()
    plan,tasks,refs = design(args.source,args.reference)
    fleet = Fleet()
    def run(spec):
        name = spec['clip']
        return list(block(fleet,verified_clip(args.source,name),name,spec['seed']))
    local_replay.run(args.folder,args.until,plan,tasks,run,lambda spec,rows:validate(spec,rows,refs))
