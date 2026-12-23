"""Replay online jump decisions over matched and interrupted optical tracks."""
import argparse
from datetime import datetime
from itertools import product
import math
from pathlib import Path

from flight import Fleet
from . import anchor_campaign as prior,local_replay
from .change_recorded import CASES,POLICIES,block,camera
from .change_stream import FOLLOW
from .joint_change import CHANNELS,FLOOR,KEEP
from .joint_controls import SUBSETS
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier

LABELS = ('verified','unknown','wrong')


def design(root):
    previous,tasks,refs = prior.design(root)
    folder = root/'Anchor872'
    if read(folder/'plan.json')!=previous:
        raise ValueError('different protected baseline')
    old = {identifier(s):{r['case']:r for r in rows if r['method']=='peak'} for s,rows in
           local_replay.collect(folder,tasks,lambda s,r:prior.validate(s,r,refs))}
    files = ('joint_change','joint_controls','joint_observer','step_evidence','change_stream',
             'change_recorded','change_recorded_campaign','anchor_trial','local_replay')
    code = {k:digest(PROJECT/'airwatch'/(k+'.py')) for k in files}
    return dict(experiment='recorded877',split='development',prior=identifier(previous),
                references=identifier(old),tasks=identifier(tasks),code=code,follow=FOLLOW,
                channels={k:list(v) for k,v in CHANNELS.items()},floor=list(FLOOR),keep=KEEP),tasks,old


def compare(a,b):
    x,y = a['first'],b['first']
    if a['early']!=b['early'] or a['verified']!=b['verified'] or bool(x)!=bool(y):
        raise ValueError('different Peak result')
    if x and (any(x[k]!=y[k] for k in ('age_s','signed','verified','t','bridge')) or
              x['current_error']!=y['current_error_m'] or x['rolling_error']!=y['error_m']):
        raise ValueError('different Peak attribution, timing or error')


def validate(spec,rows,refs):
    if [(a['case'],a['method']) for a in rows]!=list(product(CASES,POLICIES)):
        raise ValueError('missing change arm')
    old = refs[identifier(spec)]
    data = {(a['case'],a['method']):a for a in rows}
    for r in rows:
        c,m = r['case'],r['method']
        if m=='peak':
            compare(r,old[c])
        if (type(r['early']) is not bool or r['early']!=data['noisy',m]['early']
                or r['verified']!=old[c]['verified']):
            raise ValueError('changed prehistory or support')
        a = r['first']
        if not a:
            continue
        f,b = a['fit'],a['follow']
        if (not 0<=a['t']<9. or a['bridge'] not in LABELS or a['verified'] and not r['verified']
                or a['bridge']=='verified' and not a['verified']
                or a['age_s'] is not None and not 0<=a['age_s']<16.
                or a['signed'] and c in ('noisy','delay','radial150')
                or not all(0<=a[k]<math.inf for k in ('current_error','rolling_error'))):
            raise ValueError('invalid first indication')
        if f and (m not in CHANNELS or not 0<=f['unique']<=9
                  or f['exact']!=(f['offset_s']==0.) or not -3.<f['offset_s']<9.
                  or not all(0<=f[k]<math.inf for k in ('optical_error','mean_error','jump_error'))):
            raise ValueError('invalid abrupt change estimate')
        if b and (b['label'] not in LABELS or not a['t']+FOLLOW-.04<=b['t']<9.
                  or not 0<=b['error']<math.inf or a['bridge']!='verified' and b['label']=='verified'):
            raise ValueError('invalid follow-up')
    for c in CASES:
        for left,right in SUBSETS:
            a,b = data[c,left],data[c,right]
            if (a['early'] and not b['early'] or a['first'] and
                    (not b['first'] or b['first']['t']>a['first']['t'])):
                raise ValueError('decisions not nested')


def run(root,folder,until):
    plan,tasks,refs = design(root)
    fleet = Fleet()
    def measure(s):
        clip = camera.verified_clip(root/'Cadence836',s['clip'])
        return list(block(fleet,clip,s))
    return local_replay.run(folder,until,plan,tasks,measure,lambda s,r:validate(s,r,refs))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.root,a.folder,a.until)
