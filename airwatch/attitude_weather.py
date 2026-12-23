"""Body-attitude comparisons on previously recorded synthetic tracks across weather."""
import argparse
from datetime import datetime
from itertools import product
from math import isclose,isfinite
from pathlib import Path

import numpy as np
from flight import Fleet
from . import cadence_campaign as base,local_replay,pose_trial as pose
from .gap_evidence import aligned
from .integrity import GATE,separation
from .pass_protocol import fingerprint_file
from .pose_evidence import ANGLES,THRESHOLDS,wrap
from .recordings import read,MODELS
from .reserve_protocol import PROJECT,identifier
from .step_replay import verified_clip

CONDITIONS = ('nominal','delay','side25','up25')
WEATHER = ('WX_Heavy','WX_ReserveLight','WX_ReserveSquall')
TAG = 'KDAB-attitude919-development-v1'


def clips():
    for w,phase,actor in product(WEATHER,('departure','landing'),MODELS):
        if w!='WX_Heavy' or actor in ('DA42','DA62'):
            yield '_'.join((w,phase,actor)),dict(actor=actor,phase=phase,weather=w)


def design(source):
    archive = read(source/'plan.json')
    arms = dict(clips())
    if set(archive['clips'])!=set(arms):
        raise ValueError('different weather collection')
    sources = set(base.fingerprint())
    sources.update('airwatch/'+k+'.py' for k in ('attitude_weather','pose_evidence','pose_trial',
                   'gap_evidence','step_replay','local_replay','reserve_protocol','pass_protocol'))
    sources.add('docs/ATTITUDE_WEATHER.md')
    code = {k:fingerprint_file(PROJECT/k) for k in sorted(sources)}
    jobs = [dict(seed=i,clip=k) for i,k in product(range(12),sorted(arms))]
    return dict(experiment='attitude919',split='development',namespace=TAG,clips=archive['clips'],
                arms=arms,code=code,conditions=list(CONDITIONS),tasks=identifier(jobs),
                noise_deg=pose.ANGLE_NOISE_DEG,methods=list(pose.METHODS),
                shifts={k:list(pose.MAGNITUDES[k]) for k in ANGLES},
                thresholds={k:list(THRESHOLDS[k]) for k in ANGLES}),jobs


def state(fleet,clip,seed):
    key = int(identifier([TAG,clip['actor'],clip['phase'],seed])[:16],16)
    signals = base.signals(fleet,clip,pose.HZ,key)
    t = signals[1]
    noise = np.random.default_rng(key+1).normal(0.,pose.ANGLE_NOISE_DEG,(len(t),3))
    values = fleet.at(t)[clip['actor']][:,3:6]+noise
    aged = fleet.at(t-.2)[clip['actor']][:,3:6]+noise
    return signals,values,np.where((signals[0]>=base.ONSET)[:,None],aged,values)


def reports(signals,condition,sign):
    if condition=='up25':
        args = list(signals)
        args[2] = args[2]+(args[0]>=base.ONSET)[:,None]*np.array([0.,0.,25.*sign])
        return base.make_feed(args,'noisy',sign)[0]
    return base.make_feed(signals,'noisy' if condition=='nominal' else condition,sign)[0]


def matches(frames,feed):
    """Use geometry only. Retain the exact optical track and whether the current link is unique."""
    for p in aligned(frames,feed,pose.HZ):
        o = p.observation
        if o is None:
            yield p.available,None
        else:
            yield p.available,dict(epoch=(p.epoch,o['track'],tuple(o['eye_enu'])),frame=p.frame,
                  track=o['track'],sample=o,distance=None,unique=separation(o,p.point)<=GATE)


def observe(t,links,values):
    """No evaluation boundary or labels are inputs to the angle observer."""
    for field in ANGLES:
        meta = [{field:float(v)} for v in values[:,ANGLES.index(field)]]
        yield field,list(pose.observe(t,links,meta,field))


def evaluate(fleet,clip,seed):
    signals,normal,aged = state(fleet,clip,seed)
    elapsed,t = signals[:2]
    sign = (-1)**seed
    start = clip['optical'][0]['t']
    first = int(np.searchsorted(elapsed,base.ONSET))
    rows = []
    for condition in CONDITIONS:
        feed = reports(signals,condition,sign)
        links = list(matches(clip['optical'],feed))
        angles = aged if condition=='delay' else normal
        for j in range(4):
            # Three independent fields. There is no cross-channel estimator.
            shift = [0. if not j else sign*pose.MAGNITUDES[k][j-1] for k in ANGLES]
            values = angles+(elapsed>=base.ONSET)[:,None]*np.array(shift)
            events = list(observe(t,links,values))
            verified = pose.verify(clip,links)
            for expected,(k,observations) in zip(shift,events,strict=True):
                for r in pose.score(observations,verified,first,start+base.ONSET,start+base.END,expected,k):
                    provisional = False
                    if r['alert_index'] is not None:
                        last = r['alert_index']+first
                        vote, = [e for e in observations if e['method']==r['method'] and e['last']==last]
                        provisional = any(not m['unique'] for _,m in links[vote['first']:last+1])
                    rows.append(dict(condition=condition,amount=abs(expected),provisional=provisional,**r))
    return rows


def validate(spec,rows):
    keys = [(c,k,0. if not j else pose.MAGNITUDES[k][j-1],m,v)
            for c,j,k,m in product(CONDITIONS,range(4),ANGLES,pose.METHODS) for v in THRESHOLDS[k]]
    prior,availability,early = {},{},{}
    for key,r in zip(keys,rows,strict=True):
        c,k,a,m,v = key
        if (key!=(r['condition'],r['field'],r['amount'],r['method'],r['threshold'])
                or r['expected']!=a*(-1)**spec['seed'] or early.setdefault((k,m,v),r['early'])!=r['early']):
            raise ValueError('different case or prehistory')
        votes,mask,verified = r['votes'],r['verified_mask'],r['verified_votes']
        if (type(mask)!=int or mask<0 or mask.bit_count()!=verified or mask.bit_length()>45
                or not 0<=r['eligible']<=verified<=votes<=45 or m=='change' and r['eligible']>1
                or availability.setdefault((c,k,a,m),(votes,mask))!=(votes,mask)
                or (r['estimate'] is not None)!=bool(r['eligible'])
                or (r['error'] is not None)!=bool(r['eligible'])
                or r['eligible'] and (not isfinite(r['estimate']) or not 0<=r['error']<=180)):
            raise ValueError('invalid supporting measurements')
        i,x,sec = r['alert_index'],r['response'],r['alert_s']
        if ((i is None)!=(x is None) or (x is None)!=(sec is None)
                or i is not None and (type(i)!=int or not 0<=i<45 or not 0<=sec<9 or not v<=abs(x)<=180)
                or i is None and r['provisional'] or r['verified']!=bool(i is not None and (mask>>i)&1)
                or r['aligned'] and not r['verified'] or m=='level' and r['verified']!=r['aligned']
                or (r['first_error'] is not None)!=r['aligned']
                or r['aligned'] and not isclose(abs(wrap(x-r['expected'])),r['first_error'],abs_tol=1.e-7)):
            raise ValueError('invalid response')
        prev = prior.get((c,k,a,m))
        if prev and (r['early'] and not prev['early'] or i is not None and
                     (prev['alert_index'] is None or i<prev['alert_index'])):
            raise ValueError('threshold order reversed')
        prior[c,k,a,m] = r


def run(source,folder,until):
    plan,jobs = design(source)
    fleet = Fleet()
    def measure(spec):
        clip = verified_clip(source,spec['clip'])
        if any(clip[k]!=v for k,v in plan['arms'][spec['clip']].items()):
            raise ValueError('different optical source')
        return evaluate(fleet,clip,spec['seed'])
    return local_replay.run(folder,until,plan,jobs,measure,validate)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--until',type=datetime.fromisoformat,required=True)
    args = parser.parse_args()
    run(args.source,args.folder,args.until)
