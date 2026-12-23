"""Check whether a brief loss of optical measurements leaves usable jump evidence."""
import argparse
from datetime import datetime
from itertools import product
from math import isfinite
from pathlib import Path

import numpy as np

from flight import Fleet
from . import anchor_trial as prior,local_replay
from .cadence_campaign import ONSET,END,signals
from .gap_evidence import aligned
from .occluded_change import Occlusion,POLICIES
from .occlusion_controls import code
from .rate_campaign import protocol
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier
from .step_replay import verified_clip

MASKS = ('first','brief','late','expired')
CASES = ('noisy','delay','radial150','side10','side25','side100','up10','mixed','drift2')


def design(source):
    base = protocol(source,12)
    tasks = [dict(seed=i,clip=name,mask=m)
             for i,name,m in product(range(12),sorted(base['clips']),MASKS)]
    files = code()
    for k in ('occlusion_recorded','anchor_trial','recorded_region','recorded_startup_campaign',
              'clock_recorded','step_replay','rate_campaign'):
        path = 'airwatch/'+k+'.py'
        files[path] = digest(PROJECT/path)
    return dict(experiment='occlusion885',split='development',cases=list(CASES),policies=list(POLICIES),
                masks=list(MASKS),clips=base['clips'],source=base['source'],code=files,
                tasks=identifier(tasks)),tasks


def masked(frames,mask):
    if mask in ('brief','expired'):
        return prior.optical(frames,mask)
    end = ONSET+dict(first=.2,late=.4)[mask]
    return [dict(f,observations=[]) if ONSET<=f['t']-frames[0]['t']+1.e-7<end else f for f in frames]


def observe(frames,feed):
    tracker = Occlusion()
    result = []
    for p in aligned(frames,feed,5):
        result.append((p,tracker.push(p)))
    return result


def audit(clip,frames,state,delta,case,pairs):
    start = frames[0]['t']
    elapsed,t = state[:2]
    reference = prior.camera.reference(state,delta,case)
    onset = int(np.searchsorted(elapsed,ONSET))
    # Gradual growth has no step at onset, even when sampled slightly later.
    truth = np.zeros(2) if case=='drift2' else reference[onset]
    if [p.stamp for p,r in pairs]!=list(t[:len(pairs)]):
        raise ValueError('misaligned evaluation')
    output = {m:dict(early=False,first=None) for m in POLICIES}
    eligible = verified = 0
    for i,(p,r) in enumerate(pairs):
        if r is None or p.available>=start+END:
            continue
        if i<onset:
            for m,active in r['policy'].items():
                output[m]['early'] |= active
            continue
        eligible += 1
        left = i-8-r['missing']
        quality = prior.bridge(clip,frames,r['track'],pairs[left][0].frame,p.frame)
        verified += int(quality=='verified')
        v = np.array(r['optical_jump_right_up_m'])
        bracket = r['optical_bracket_s']
        for m,active in r['policy'].items():
            if active and output[m]['first'] is None:
                output[m]['first'] = dict(quality=quality,time=p.available-start-ONSET,
                    covered=bool(bracket[0]<t[onset]<=bracket[1]),
                    exact=bool(r['report_bracket_s'][1]==t[onset]),missing=r['missing'],
                    error=float(np.linalg.norm(v-truth)),
                    signed=bool(np.linalg.norm(truth)>=.1 and v@truth>0.))
    return dict(eligible=eligible,verified=verified,policies=output)


def evaluate(fleet,clip,spec):
    seed = spec['seed']
    state = signals(fleet,clip,5,int(identifier([spec['clip'],seed,5,'cadence836'])[:12],16))
    frames = masked(clip['optical'],spec['mask'])
    results = {}
    for case in CASES:
        feed,delta = prior.reports(state,case,(-1)**seed)
        records = observe(frames,feed)
        results[case] = audit(clip,frames,state,delta,case,records)
    return results


def validate(spec,rows):
    if set(rows)!=set(CASES):
        raise ValueError('missing optical gap comparison')
    for case,r in rows.items():
        policies = r['policies']
        if set(policies)!=set(POLICIES) or not 0<=r['verified']<=r['eligible']<=45:
            raise ValueError('invalid opportunities')
        limit = -1.
        for k in POLICIES:
            a = policies[k]
            b = a['first']
            if a['early']!=rows['noisy']['policies'][k]['early']:
                raise ValueError('post-change input selected prehistory')
            if b is None:
                limit = float('inf')
                continue
            if (not r['eligible'] or not 0.<=b['time']<9. or b['time']<limit or b['missing'] not in (1,2)
                    or not isfinite(b['error']) or b['error']<0.
                    or b['quality'] not in ('wrong','unknown','verified')
                    or b['quality']=='verified' and not r['verified']
                    or b['signed'] and case in ('noisy','delay','radial150','drift2')
                    or b['exact'] and not b['covered']):
                raise ValueError('invalid first indication')
            limit = b['time']


def run(source,folder,until):
    plan,tasks = design(source)
    fleet = Fleet()
    return local_replay.run(folder,until,plan,tasks,
        lambda s:evaluate(fleet,verified_clip(source,s['clip']),s),validate)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = parser.parse_args()
    run(a.source,a.folder,a.until)
