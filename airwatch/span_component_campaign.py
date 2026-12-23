"""Freeze two development comparisons of signed optical height and horizontal depth."""
import argparse
from datetime import datetime
import math
from pathlib import Path

from flight import Fleet
from . import local_replay, pose_campaign, recorded_clock_campaign
from .recordings import read
from .reserve_protocol import PROJECT, digest, identifier
from .span_components import AXES, FRACTIONS, interval
from .span_component_trial import CASES, CONTROLS, block
from .step_replay import verified_clip

SOURCES = dict(cadence='Cadence836', native='NativeInputs843')


def design(source,root):
    base = root/SOURCES[source]
    camera = source=='cadence'
    p = (recorded_clock_campaign if camera else pose_campaign).protocol(base,12)
    if any(digest(base/(k+'.json'))!=v for k,v in p['clips'].items()):
        raise ValueError('changed camera inputs')
    tasks = list(recorded_clock_campaign.schedule(p))
    refs = {}
    if camera:
        folder = root/'Elevation857'
        old = read(folder/'plan.json')
        if old['tasks']!=identifier(tasks) or old['experiment']!='elevation857':
            raise ValueError('different reference schedule')
        for spec,rows in local_replay.collect(folder,tasks,lambda s,r:None):
            matched = {r['case']:r for r in rows if r['case'] in CASES and r['duration']==6.}
            if set(matched)!=set(CASES)-{'down10','up_ground500'}:
                raise ValueError('incomplete height references')
            refs[identifier(spec)] = matched
    files = ('span_component_campaign','span_component_trial','span_component_stream',
             'span_components','elevation','elevation_stream','elevation_trial','height_recorded',
             'clock_stream','clock_recorded','step_stream','rate_capture','bearing_rate',
             'recorded_clock_campaign','pose_campaign')
    code = {k:digest(PROJECT/'airwatch'/(k+'.py')) for k in files}
    plan = dict(experiment='components863' if camera else 'components864',source=source,
                split='development',cases={k:list(v) for k,v in CASES.items()},controls=CONTROLS,
                fractions=list(FRACTIONS),prior=identifier(p),clips=p['clips'],arms=p.get('arms',{}),
                refs=identifier(refs),tasks=identifier(tasks),code=code,endpoint=73)
    return plan,tasks,refs


def validate(spec,rows,refs):
    if [r['case'] for r in rows]!=list(CASES):
        raise ValueError('missing arm')
    reference = refs[identifier(spec)] if refs else {}
    for r in rows:
        link,bear,d = r['link'],r['bearing_link'],r['decision_s']
        ready = r['status']=='ready'
        scale = r['span']
        ok = scale['status']=='estimated'
        states = ('unknown','wrong','verified','unavailable')
        if (link not in states or bear not in states or ready!=(bear!='unavailable')
                or ready!=(d is not None) or ready and not 15.6<=d<16.
                or not ready and scale['status']!='unavailable'
                or ready and scale['status'] not in ('estimated','outside_geometry','insufficient_scale')
                or ok!=(link!='unavailable') or link=='verified' and bear!='verified'
                or (r['audit'] is not None)!=(link=='verified')):
            raise ValueError('inconsistent endpoint attribution')
        ref = reference.get(r['case'])
        if ref and (bear!=ref['link'] or d!=ref['decision_s'] or r['bearing']!=ref['fit']):
            raise ValueError('changed bearing reference')
        if not ok:
            continue
        if (not 25<=len(scale['stamps_s'])<=31 or scale['samples']!=len(scale['stamps_s'])
                or sorted(set(scale['stamps_s']))!=scale['stamps_s']
                or not 0<scale['span_min_m']<=scale['span_mean_m']<=scale['span_max_m']<math.inf):
            raise ValueError('invalid scale support')
        for k in AXES:
            a = scale[k]
            if (not math.isfinite(a['estimate_m']) or not 0<a['sensitivity_m']<math.inf
                    or not 0<=a['base_m']<math.inf or a['base_m']!=a['noise_m']+a['clock_m']+a['optical_m']
                    or a['intervals']!=[interval(a,f) for f in FRACTIONS]):
                raise ValueError('invalid signed estimate')
        if link=='verified':
            q = r['audit']
            if (not all(math.isfinite(v) for v in q.values())
                    or min(q['max_fraction'],q['max_deg'])<0):
                raise ValueError('invalid reference check')


def run(source,root,folder,until):
    plan,tasks,refs = design(source,root)
    fleet = Fleet()
    def measure(spec):
        clip = verified_clip(root/SOURCES[source],spec['clip'])
        return list(block(fleet,clip,spec,source))
    return local_replay.run(folder,until,plan,tasks,measure,lambda s,r:validate(s,r,refs))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',choices=SOURCES)
    p.add_argument('root',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    run(a.source,a.root,a.folder,a.until)
