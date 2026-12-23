"""Run a bounded local elevation replay against a verified height study."""
import argparse
from datetime import datetime
from itertools import product
import math
from pathlib import Path

from flight import Fleet
from . import height_campaign as h, recorded_height_campaign as rh, local_replay
from .elevation_stream import CAPS
from .elevation_trial import CONTROLS, EXTRA, SOURCES, analytical, recorded, settings
from .recordings import read
from .reserve_protocol import PROJECT, digest, identifier
from .step_replay import verified_clip


def design(source, root):
    if source == 'analytical':
        plan, tasks, _ = h.design(root/'Clock845')
        baseline = root/'Height851'
        check = h.validate
    elif source == 'recorded':
        plan, tasks, old = rh.design(root/'Cadence836', root/'RecordedClock846')
        baseline = root/'RecordedHeight852'
        def check(spec, results):
            rh.validate(spec, results, old[identifier(spec)])
        if any(digest(root/'Cadence836'/(k+'.json')) != v for k,v in plan['clips'].items()):
            raise ValueError('changed synthetic inputs')
    else:
        raise ValueError('invalid source')
    if read(baseline/'plan.json') != plan:
        raise ValueError('height reference plan mismatch')
    refs = {identifier(s):[r for r in rows if r['arm']=='constant']
            for s,rows in local_replay.collect(baseline, tasks, check)}
    code = {k:digest(PROJECT/'airwatch'/(k+'.py')) for k in
            ('elevation', 'elevation_trial', 'elevation_stream', 'elevation_campaign',
             'height_campaign', 'recorded_height_campaign', 'clock_stream', 'local_replay')}
    cases, sigmas, durations = settings(source)
    return dict(experiment='elevation856' if source=='analytical' else 'elevation857',
                source=source, split='development', baseline=identifier(plan), code=code,
                references=identifier(refs), controls=CONTROLS[source], cases=cases, sigmas=sigmas,
                durations=durations, caps=list(CAPS), bound_s=.25, design_m=50.,
                tasks=identifier(tasks)), tasks, refs


def validate(source, spec, rows, refs):
    if [(r['case'], r['sigma'], r['duration']) for r in rows] != list(product(*settings(source))):
        raise ValueError('incomplete study')
    ref = {(r['case'], r.get('sigma', 3.), r['duration']):r for r in refs[identifier(spec)]}
    for r in rows:
        c, d, s = r['case'], r['duration'], r['sigma']
        link, when, fit = r['link'], r['decision_s'], r['fit']
        if c in EXTRA:
            expected = (-1)**spec['seed']*dict(up_reverse150=-10., up_ground150=10.).get(c, 0.)
        else:
            b = ref[c, s, d]
            expected = b['expected_m']
            if (link,when) != (b.get('link','assumed'), b.get('decision_s')):
                raise ValueError('changed optical support')
        if r['expected_m'] != expected:
            raise ValueError('changed scoring target')
        if source == 'recorded':
            if (link not in ('verified', 'wrong', 'unknown', 'unavailable')
                    or (link=='unavailable') != (when is None)
                    or when is not None and not 7.+d <= when < 16.):
                raise ValueError('invalid optical support')
        elif link != 'assumed' or when is not None:
            raise ValueError('analytical geometry has no camera verification')
        if link=='unavailable':
            if fit != dict(status='unavailable'):
                raise ValueError('invalid estimate with no sightline')
            continue
        if fit['status']=='outside_geometry':
            if len(fit)!=1:
                raise ValueError('value outside geometry')
            continue
        if (fit['status']!='estimated' or not all(math.isfinite(fit[k]) for k in
                ('estimate_m','mean_time_s','base_m','max_weight','noise_m','clock_m','sensitivity'))
                or min(fit['noise_m'],fit['clock_m'],fit['sensitivity']) < 0
                or fit['base_m'] != fit['noise_m']+fit['clock_m']
                or not 0 < fit['max_weight'] <= 1.0000001):
            raise ValueError('invalid uncertainty')
        excess = max(0., abs(fit['estimate_m'])-fit['noise_m']-fit['clock_m'])
        critical = excess/fit['sensitivity'] if fit['sensitivity'] else (None if excess else 0.)
        if fit['critical_m'] != critical:
            raise ValueError('invalid horizontal allowance')


def run(source, root, folder, until):
    plan, tasks, refs = design(source, root)
    fleet = Fleet()
    def measure(spec):
        if source=='analytical':
            return list(analytical(fleet, spec))
        clip = verified_clip(root/'Cadence836', spec['clip'])
        return list(recorded(fleet, clip, spec))
    return local_replay.run(folder, until, plan, tasks, measure,
                            lambda s,r:validate(source,s,r,refs))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', choices=SOURCES)
    p.add_argument('root', type=Path)
    p.add_argument('folder', type=Path)
    p.add_argument('--until', type=datetime.fromisoformat, required=True)
    a = p.parse_args()
    run(a.source, a.root, a.folder, a.until)
