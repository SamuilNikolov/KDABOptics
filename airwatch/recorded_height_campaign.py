"""Compare vertical estimates with the frozen optical support of RecordedClock846."""
import argparse
from datetime import datetime
from itertools import product
import math
from pathlib import Path

from flight import Fleet
from . import local_replay,recorded_clock_campaign as clock
from .height_recorded import BASE,CASES,CONTROLS,DURATIONS,ARMS,block
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier
from .step_replay import verified_clip


def design(source,baseline):
    p = read(baseline/'plan.json')
    if p!=clock.protocol(source,12):
        raise ValueError('different clock trial')
    task = list(clock.schedule(p))
    refs = {identifier(s):rows for s,rows in local_replay.collect(baseline,task,clock.validate)}
    code = {k:digest(PROJECT/'airwatch'/(k+'.py')) for k in ('height_recorded','axis_profile',
            'height_trial','clock_trial','phase_inputs','recorded_height_campaign')}
    plan = dict(source=identifier(p),code=code,references=identifier(refs),split='development',
                experiment='recorded_height852',cases=list(CASES),arms=list(ARMS),durations=list(DURATIONS),
                index=p['index'],bound=.25,sigma=3.,repeats=12,clips=p['clips'])
    return plan,task,refs


def validate(spec,rows,baseline):
    if [(r['case'],r['duration'],r['arm']) for r in rows]!=list(product(CASES,DURATIONS,ARMS)):
        raise ValueError('incomplete recorded height grid')
    ref = {(r['case'],r['duration']):r for r in baseline if r['bound']==.25}
    index = {}
    for r in rows:
        c,d,k = r['case'],r['duration'],r['arm']
        index[c,d,k] = r
        expected = (-1)**spec['seed']*(25. if c=='up25' else 10.) if c in CONTROLS else 0.
        if r['expected_m']!=(None if c=='radial150' else expected):
            raise ValueError('wrong recorded vertical target')
        link,when = r['link'],r['decision_s']
        status = r['status']
        ready = status!='unavailable'
        base = index[c,d,'constant']
        if (link not in ('verified','wrong','unknown','unavailable') or (link,when)!=(base['link'],base['decision_s'])
                or (link!='unavailable')!=ready or ready!=(when is not None)
                or ready and not 7.+d<=when<16. or status not in ('unavailable','unbounded','inconsistent','bounded')
                or (status=='bounded')!=r['valid']):
            raise ValueError('invalid endpoint or changed support')
        if c in BASE:
            b = ref[c,d]
            if ((link,when)!=(b['link'],b['decision_s'])
                    or k=='constant' and (status=='inconsistent')!=(b['status']=='inconsistent')):
                raise ValueError('failed to reproduce clock support')
        if ready:
            if not 1<=r['scatter']<math.inf or (r['scatter']>4.)!=(status=='inconsistent'):
                raise ValueError('unexpected residual scatter')
            if k=='selected':
                if r['mode'] not in ('constant','horizontal','lateral') or r!=dict(index[c,d,r['mode']],arm=k):
                    raise ValueError('invalid selection')
            elif r['mode']!=k:
                raise ValueError('wrong model')
        elif r['mode'] is not None or r['scatter'] is not None:
            raise ValueError('fit without support')
        lo,x,hi = (r[label+'_m'] for label in ('low','estimate','high'))
        if r['valid']:
            if not -math.inf<lo<=x<=hi<math.inf or r['sign']!=(1 if lo>0 else -1 if hi<0 else 0):
                raise ValueError('invalid height estimate')
        elif r['sign'] or any(v is not None for v in (lo,x,hi)):
            raise ValueError('unsupported height estimate')


def run(source,baseline,folder,until):
    if folder.resolve() in (source.resolve(),baseline.resolve()):
        raise ValueError('choose a fresh folder')
    plan,tasks,refs = design(source,baseline)
    fleet = Fleet()
    def measure(spec):
        name = spec['clip']
        return list(block(fleet,verified_clip(source,name),name,spec['seed']))
    return local_replay.run(folder,until,plan,tasks,measure,lambda s,r:validate(s,r,refs[identifier(s)]))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('baseline',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    args = p.parse_args()
    run(args.source,args.baseline,args.folder,args.until)
