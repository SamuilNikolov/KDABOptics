"""Bounded paired pose, altitude and slant range replay on native Diamond views."""
import argparse
from datetime import datetime
from itertools import product
from math import isclose,isfinite
from pathlib import Path

from flight import Fleet
from . import local_replay
from .cadence_campaign import ONSET,END,fingerprint
from .native_pair import AIRFRAMES,ARMS,PASSES,COATS,name
from .pose_evidence import FIELDS,ANGLES,EARLIER,RECENT,THRESHOLDS,wrap
from .pose_trial import MAGNITUDES,METHODS,HZ,ANGLE_NOISE_DEG,block
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier
from .step_replay import verified_clip


def inventory(base):
    if (base['experiment']!='native_inputs843' or len(base['clips'])!=80 or
            set(base['clips'])!=set(base['arms'])):
        raise ValueError('incomplete native cache')
    for actor,phase in product(AIRFRAMES,PASSES):
        clocks = set()
        for coat,(width,method) in product(COATS,ARMS):
            key = name(actor,phase,coat,width)+'_'+method
            arm = base['arms'][key]
            if arm!=dict(actor=actor,phase=phase,coat=coat,width=width,method=method,clock=arm['clock']):
                raise ValueError('arm metadata differs from clip identity')
            clocks.add(arm['clock'])
        if len(clocks)!=1:
            raise ValueError('unpaired optical clocks')


def protocol(source,repeats):
    if not 2<=repeats<=24 or repeats%2:
        raise ValueError('expected an even repeat count between 2 and 24')
    base = read(source/'plan.json')
    inventory(base)
    code = fingerprint()
    for module in ('pose_campaign','pose_trial','pose_evidence','step_replay','local_replay',
                   'native_inputs','native_pair','reserve_protocol','recordings','weather_campaign'):
        file = 'airwatch/'+module+'.py'
        code[file] = digest(PROJECT/file)
    return dict(experiment='pose843',split='development',source=identifier(base),original=base['source'],
                source_plan=base['source_plan'],arms=base['arms'],clips=base['clips'],code=code,
                repeats=repeats,methods=list(METHODS),hz=HZ,earlier=EARLIER,recent=RECENT,
                angle_noise_deg=ANGLE_NOISE_DEG,thresholds={k:list(v) for k,v in THRESHOLDS.items()},
                changes={k:list(v) for k,v in MAGNITUDES.items()})


def schedule(plan):
    for seed in range(plan['repeats']):
        for clip in sorted(plan['clips']):
            yield dict(seed=seed,clip=clip)


def validate(spec,rows):
    expected = [(k,a,m,t) for k in FIELDS for a in (0.,*MAGNITUDES[k])
                for m in METHODS for t in THRESHOLDS[k]]
    if [(r['field'],r['amount'],r['method'],r['threshold']) for r in rows]!=expected:
        raise ValueError('incomplete pose design')
    early,counts,prior = {},{},{}
    for r in rows:
        k,a,m,t = r['field'],r['amount'],r['method'],r['threshold']
        if (r['expected']!=a*(-1)**spec['seed']
                or early.setdefault((k,m,t),r['early'])!=r['early']):
            raise ValueError('wrong sign or unequal prehistory')
        stats = tuple(r[key] for key in ('votes','verified_votes','eligible','estimate','error','verified_mask'))
        votes,verified,n,estimate,error,mask = stats
        if (not 0<=n<=verified<=votes<=(END-ONSET)*HZ or (m=='change' and n>1)
                or type(mask) is not int or mask<0 or mask.bit_count()!=verified
                or mask.bit_length()>(END-ONSET)*HZ
                or (estimate is not None)!=bool(n) or (error is not None)!=bool(n)
                or n and not (isfinite(estimate) and 0<=error<float('inf'))):
            raise ValueError('bad pose measure counts')
        if counts.setdefault((k,a,m),stats)!=stats:
            raise ValueError('threshold changed availability or accuracy')
        previous = prior.get((k,a,m))
        prior[k,a,m] = r
        alert,response = r['alert_s'],r['response']
        if (previous and (r['early'] and not previous['early'] or alert is not None and
                          (previous['alert_s'] is None or previous['alert_s']>alert))):
            raise ValueError('raising the threshold produced an earlier response')
        i = r['alert_index']
        if ((alert is None)!=(response is None) or (alert is None)!=(i is None)
                or i is not None and (type(i) is not int or not 0<=i<(END-ONSET)*HZ
                                      or r['verified']!=bool((mask>>i)&1))
                or alert is not None and (not votes or not 0<=alert<END-ONSET or not t<=abs(response)<float('inf'))
                or r['verified'] and (not verified or alert is None)
                or r['aligned'] and not r['verified']
                or m=='level' and r['verified']!=r['aligned']
                or (r['first_error'] is not None)!=r['aligned']):
            raise ValueError('inconsistent response')
        if r['aligned']:
            delta = response-r['expected']
            if not isclose(r['first_error'],abs(wrap(delta) if k in ANGLES else delta),abs_tol=1.e-7):
                raise ValueError('inconsistent first-response error')


def measure(fleet,source,plan,spec):
    clip = verified_clip(source,spec['clip'])
    arm = plan['arms'][spec['clip']]
    if (clip['actor']!=arm['actor'] or clip['phase']!=arm['phase'] or clip['weather']!='WX_Heavy'
            or len(clip['optical'])!=480 or identifier([f['t'] for f in clip['optical']])!=arm['clock']):
        raise ValueError('wrong optical input')
    return list(block(fleet,clip,spec['seed']))


def run(source,folder,until,repeats):
    if source.resolve()==folder.resolve():
        raise ValueError('expected different output folder')
    plan = protocol(source,repeats)
    fleet = Fleet()
    return local_replay.run(folder,until,plan,schedule(plan),
                            lambda s:measure(fleet,source,plan,s),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    p.add_argument('--repeats',type=int,default=12)
    args = p.parse_args()
    run(args.source,args.folder,args.until,args.repeats)
