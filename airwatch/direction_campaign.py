"""Check report and span distance comparisons with both position directions."""
import argparse
from datetime import datetime
from pathlib import Path

from flight import Fleet
from . import joint_campaign,local_replay
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier
from .step_replay import verified_clip
from .velocity_direction import DIRECTIONS,POINTS,SCALES,THRESHOLD,VELOCITIES,WINDOW,block,settings


def design(source,rates,joint):
    base,tasks,controls = joint_campaign.design(source,rates)
    if base!=read(joint/'plan.json'):
        raise ValueError('expected joint motion baseline')
    def check(s,r):
        joint_campaign.validate(s,r,controls)
    refs = {identifier(spec):rows for spec,rows in local_replay.collect(joint,tasks,check)}
    code = {k:digest(PROJECT/'airwatch'/(k+'.py')) for k in
            ('direction_campaign','velocity_direction','scale_velocity')}
    plan = dict(experiment='direction855',split='development',source=base['source'],clips=base['clips'],
                baseline=identifier(base),references=identifier(refs),code=code,hz=5,repeats=12,
                directions=[list(k) for k in DIRECTIONS],velocities=list(VELOCITIES),
                threshold=THRESHOLD,window=WINDOW,scales=list(SCALES))
    return plan,tasks,refs


def validate(spec,rows,baseline):
    if [(r['position'],r['orientation'],r['case'],r['scale']) for r in rows]!=list(settings()):
        raise ValueError('unexpected velocity design')
    ref = {(r['position'],r['case'],r['scale']):r for r in baseline}
    support = {}
    for r in rows:
        p,o,c,k = (r[f] for f in ('position','orientation','case','scale'))
        if o!='opposite' and k in ('reported','span'):
            old = ref[p,c,k]
            if any(r[f]!=old[f] for f in r if f!='orientation'):
                raise ValueError('original velocity comparison differs')
        values = tuple(r[f] for f in ('votes','settled_votes','verified'))
        # The profiled and fixed-scale arms see the same data if they
        # have the same span requirement. Velocity never chooses support.
        key = p,o,k in ('span','midpoint','segment')
        if values!=support.setdefault(key,values):
            raise ValueError('changed voting exposure')
        votes,settled,n = values
        a,b,d = r['first_s'],r['verified_s'],r['settled_s']
        error = r['error_p50']
        if (not 0<=settled<=votes<=n<=45
                or a is not None and not .5-1.e-6<=a<9.
                or b is not None and (b!=a or not votes)
                or d is not None and (a is None or not a<=d<9. or not settled)
                or (error is not None)!=(k in POINTS and n>0)
                or error is not None and not 0<=error<float('inf')):
            raise ValueError('invalid velocity measurement')


def run(source,rates,joint,folder,until):
    if folder.resolve() in (source.resolve(),rates.resolve(),joint.resolve()):
        raise ValueError('choose a fresh destination')
    plan,tasks,refs = design(source,rates,joint)
    fleet = Fleet()
    def measure(s):
        name = s['clip']
        return list(block(fleet,verified_clip(source,name),name,s['seed']))
    return local_replay.run(folder,until,plan,tasks,measure,lambda s,r:validate(s,r,refs[identifier(s)]))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('rates',type=Path)
    p.add_argument('joint',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    args = p.parse_args()
    run(args.source,args.rates,args.joint,args.folder,args.until)
