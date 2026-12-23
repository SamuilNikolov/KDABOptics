"""Replay the same synthetic packet under four receiver conditions and three gap rules."""
import argparse
from datetime import datetime
from itertools import product
import math
from pathlib import Path

from flight import Fleet
from . import local_replay
from .delivery_campaign import protocol
from .intermittent_trial import CASES, GAPS, PROFILES, measure, target
from .reserve_protocol import PROJECT, digest, identifier
from .step_replay import verified_clip


def design(root):
    base = root/'Cadence836'
    prior = protocol(base,12)
    files = ('intermittent_campaign','intermittent_trial','intermittent_height',
             'elevation','elevation_stream','elevation_trial','height_recorded',
             'clock_stream','clock_recorded','step_stream','rate_capture','bearing_rate')
    code = {f:digest(PROJECT/'airwatch'/(f+'.py')) for f in files}
    if any(digest(base/(k+'.json'))!=v for k,v in prior['clips'].items()):
        raise ValueError('changed tracks')
    tasks = [dict(clip=k,seed=i,profile=p,hold_ms=h) for i,k,(p,h) in
             product(range(12),sorted(prior['clips']),PROFILES)]
    return dict(experiment='intermittent862', split='development', prior=identifier(prior),
                clips=prior['clips'], cases=list(CASES), gaps=list(GAPS), code=code,
                tasks=identifier(tasks), endpoint=73), tasks


def validate(spec, rows):
    if ([(r['case'],r['gaps']) for r in rows]!=list(product(CASES,GAPS))
            or len({r['released'] for r in rows})!=1 or not 0<=rows[0]['released']<=80
            or len({r['status']=='absent' for r in rows})!=1):
        raise ValueError('inconsistent transport or cases')
    for i,r in enumerate(rows):
        ready = r['status']=='ready'
        f, link, d = r['fit'], r['link'], r['decision_s']
        if (r['expected_m']!=target(r['case'],spec['seed']) or r['duration']!=6. or r['sigma']!=3.
                or link not in ('verified','wrong','unknown','unavailable')
                or ready!=(link!='unavailable')
                or (not ready and f!=dict(status='unavailable'))
                or (r['status']=='absent' and d is not None)
                or (d is not None and not 14.6<=d<=17.)):
            raise ValueError('unexpected endpoint')
        if r['gaps'] and rows[i-1]['status']=='ready':
            if dict(r,gaps=r['gaps']-1)!=rows[i-1]:
                raise ValueError('changed existing fit')
        if not ready:
            continue
        if (d is None or not 25<=r['samples']<=31 or (not r['gaps'] and r['samples']!=31)
                or not 15.6+spec['hold_ms']/1000.<=d<=16.+spec['hold_ms']/1000.
                or f['status'] not in ('estimated','outside_geometry')):
            raise ValueError('invalid measurement support')
        if f['status']=='estimated' and (not all(math.isfinite(f[k]) for k in
              ('estimate_m','mean_time_s','base_m','max_weight','noise_m','clock_m','sensitivity'))
              or f['base_m']!=f['noise_m']+f['clock_m'] or not 0<f['max_weight']<=1.000001
              or min(f['noise_m'],f['clock_m'],f['sensitivity'])<0):
            raise ValueError('invalid height')


def run(root, folder, until):
    plan, tasks = design(root)
    fleet = Fleet()
    def evaluate(s):
        clip = verified_clip(root/'Cadence836',s['clip'])
        return list(measure(fleet,clip,s))
    return local_replay.run(folder,until,plan,tasks,evaluate,validate)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.root,a.folder,a.until)
