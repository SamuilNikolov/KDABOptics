"""Paired visibility and retained association experiment at 5 Hz."""
import argparse
from datetime import datetime
from itertools import product
import math
from pathlib import Path

from flight import Fleet
from . import local_replay, rapid_campaign as prior
from .anchor_trial import block, CASES, LIMITS, METHODS, VISIBILITY, camera, GATE
from .integrity import VISUAL_GAP
from .recordings import read
from .reserve_protocol import PROJECT,digest,identifier


def design(root):
    ref,tasks,previous = prior.design('recorded',root)
    folder = root/'Rapid859'
    if ref!=read(folder/'plan.json'):
        raise ValueError('different reference experiment')
    def validate_reference(s,r):
        prior.validate('recorded',s,r,previous)
    checks = {identifier(s):[identifier(a) for a in rows if a['method'] in METHODS]
              for s,rows in local_replay.collect(folder,tasks,validate_reference)}
    settings = [dict(s,profile=p) for s,p in product(tasks,VISIBILITY)]
    code = {k:digest(PROJECT/'airwatch'/(k+'.py')) for k in
            ('anchor_trial','anchor_campaign','rapid_campaign','rapid_scale','recorded_region',
             'clock_recorded','gap_evidence','compare','integrity','local_replay')}
    plan = dict(experiment='anchor872',split='development',cases=list(CASES),methods=list(METHODS),
                limits=list(LIMITS),visibility=list(VISIBILITY),gate_deg=GATE,visual_gap=VISUAL_GAP,
                prior=identifier(ref),tasks=identifier(settings),references=identifier(checks),code=code,
                clips=read(root/'Cadence836'/'plan.json')['clips'])
    return plan,settings,checks


def validate(spec,rows,refs):
    if [(r['case'],r['method']) for r in rows]!=list(product(CASES,METHODS)):
        raise ValueError('changed arm inventory')
    if spec['profile']=='continuous':
        key = identifier(dict(seed=spec['seed'],clip=spec['clip']))
        if [r['baseline'] for r in rows if r['case'] in camera.CASES]!=refs[key]:
            raise ValueError('different baseline measurements')
    before = {}
    for r in rows:
        if (not 0<=r['pre']<=35 or not 0<=r['unique']<=r['seen']<=45
                or not 0<=r['verified']<=r['seen'] or spec['profile']=='cold' and r['pre']
                or type(r['early']) is not bool):
            raise ValueError('inconsistent support')
        pre = r['pre'],r['early']
        if before.setdefault(r['method'],pre)!=pre:
            raise ValueError('post-change intervention leaked into baseline')
        a = r['first']
        if not a:
            continue
        if (not 0<=a['t']<9. or not 0<=a['unique_votes']<=2
                or a['bridge'] not in ('unknown','wrong','verified')
                or a['bridge']=='verified' and not a['verified']
                or a['verified'] and not r['verified'] or a['only_history'] and a['unique_votes']
                or a['pre_anchor'] and (a['age_s'] is None or a['unique_votes']==2)
                or not 0<=a['target_m']<math.inf or not 0<=a['error_m']<math.inf
                or not 0<=a['current_m']<math.inf or not 0<=a['current_error_m']<math.inf
                or not 0<=a['lower_m']<=a['estimate_m']+1.e-7<math.inf
                or abs(a['estimate_m']-a['current_m'])>a['current_error_m']+1.e-7
                or a['signed'] and (a['target_m']<.1 or r['case'] in ('noisy','delay','radial150'))):
            raise ValueError('inconsistent response evidence')
        x,y = a['age_s'],a['continuous_s']
        if (x is not None and not 0<=x<16. or y is not None and (x is None or not x<=y<16.)
                or (a['unique_votes']==2)!=(x==0.) or (x==0.)!=(y==0.)):
            raise ValueError('inconsistent anchor time')


def run(root,folder,until):
    plan,tasks,refs = design(root)
    fleet = Fleet()
    def measure(spec):
        clip = camera.verified_clip(root/'Cadence836',spec['clip'])
        return list(block(fleet,clip,spec))
    return local_replay.run(folder,until,plan,tasks,measure,lambda s,r:validate(s,r,refs))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.root,a.folder,a.until)
