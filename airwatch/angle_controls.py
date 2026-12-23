"""Unshifted development exposure with range bins and separation of jump and level starts."""
import argparse
from datetime import datetime
from itertools import product
from pathlib import Path

import numpy as np

from flight import Fleet,sample
from . import local_replay
from .angle_floor import ANGLES,decisions
from .control_exposure import draw,stream
from .dose_grid import norm
from .joint_controls import contiguous
from .pass_protocol import design as original,fingerprint_file
from .recordings import MODELS
from .reserve_protocol import identifier,PROJECT

MODES = [('nominal','steady'),('quick','steady'),('persistent_optics','steady'),
         ('slow','steady')]+[('combined',m) for m in ('steady','delayed','interrupted','both')]
BINS = (2500.,5000.)
REPEATS = 36
TAG = 'KDAB-dev-angle887-v1'


def design():
    tasks = [dict(actor=a,repeat=i,profile=p,mode=m) for i,a,(p,m) in product(range(REPEATS),MODELS,MODES)]
    code = original('joint5')['code']
    for name in ('angle_controls','angle_floor','control_exposure','joint_controls','gap_evidence'):
        file = 'airwatch/'+name+'.py'
        code[file] = fingerprint_file(PROJECT/file)
    return dict(experiment='angle887',split='development',namespace=TAG,code=code,
                thresholds=ANGLES,range_bins=list(BINS),tasks=identifier(tasks)),tasks


def replay(packets):
    n = len(packets)
    eligible = np.zeros(n,bool)
    jump = eligible.copy()
    level = {k:eligible.copy() for k in ANGLES}
    for start,end in contiguous(packets):
        for j in range(start,end,416):
            a,b = max(start,j-96),min(end,j+416)
            if b-a<6:
                continue
            block = packets[a:b]
            t = np.array([p.stamp for p in block])
            rays = np.array([p.observation['ray_enu'] for p in block])
            points = np.array([p.point for p in block])-block[0].observation['eye_enu']
            obs,out = decisions(t,rays,points[None,:,:])
            eligible[j:b] = obs['valid'][j-a:]
            jump[j:b] = obs['origin']['joint5'][0,j-a:]>=0
            for k in level:
                level[k][j:b] = out[k]['level'][0,j-a:]
    return eligible,jump,level


def summarize(packets,distances):
    eligible,jump,level = replay(packets)
    bins = np.searchsorted(BINS,distances,side='right')
    def totals(mask):
        return np.bincount(bins[mask],minlength=len(BINS)+1).tolist()
    rows = {}
    for k,v in level.items():
        active = v|jump
        starts = active & ~np.r_[False,active[:-1]]
        rows[k] = dict(active=totals(active),level=totals(starts&~jump),
                       jump=totals(starts&~v),both=totals(starts&v&jump))
    return dict(packets=totals(np.ones(len(packets),bool)),eligible=totals(eligible),methods=rows)


def evaluate(fleet,spec):
    from .pass_measurements import EYE
    actor = spec['actor']
    seed = int(identifier([TAG,actor,spec['repeat']])[:16],16)
    z = draw(np.random.default_rng(seed),fleet.info[actor]['period'])
    def position(t):
        return sample(fleet.tracks[actor],t)[:,:3]
    packets = list(stream(position,z,spec['profile'],spec['mode']))
    # Only downstream summaries see the actual aircraft distance.
    return summarize(packets,norm(position(z.t)-EYE))


def validate(spec,obj):
    n = 5*(600 if spec['actor'] in ('C172P','DA42','DA62') else 960)
    ready = n*9//10 if spec['mode'] in ('interrupted','both') else n-5
    if sum(obj['packets'])!=n or sum(obj['eligible'])!=ready or set(obj['methods'])!=set(ANGLES):
        raise ValueError('incomplete controls')
    fields = ('active','level','jump','both')
    for k in ANGLES:
        row = obj['methods'][k]
        if set(row)!=set(fields):
            raise ValueError('unknown branch')
        vectors = [obj['packets'],obj['eligible']]+[row[f] for f in fields]
        if any(len(v)!=len(BINS)+1 or any(type(i) is not int or i<0 for i in v) for v in vectors):
            raise ValueError('invalid bin counts')
        for packets,eligible,active,level,jump,both in zip(*vectors,strict=True):
            if not level+jump+both<=active<=eligible<=packets:
                raise ValueError('invalid start accounting')
    counts = [obj['methods'][k]['active'] for k in ANGLES]
    if np.any(np.diff(counts,axis=0)>0):
        raise ValueError('non-nested active sets')


def run(folder,until):
    plan,tasks = design()
    fleet = Fleet()
    return local_replay.run(folder,until,plan,tasks,lambda s:evaluate(fleet,s),validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.folder,a.until)
