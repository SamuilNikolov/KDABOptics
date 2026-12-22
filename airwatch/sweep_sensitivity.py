"""Audit candidate stability and matched paint shifts across three motion histories."""
import argparse
from collections import Counter,defaultdict
from itertools import product

from .contour_sensitivity import matched_response
from .material_trials import AIRFRAMES,PASSES
from .paint_limits import study
from .paint_response import quantile
from .score import table
from .sensor_delta import config
from .sweep_delta import validate
from .weather_data import ROOT

ARMS = ('rank','slow','slow_search')


def persistence(actor,samples):
    """Uninterrupted leading candidate on one track. A missing score interrupts a streak."""
    if not samples or actor not in AIRFRAMES:
        raise ValueError('invalid material trial')
    counts = Counter()
    last = None
    streak = 0
    margins = []
    for i,r in enumerate(samples):
        if r['frame']!=i or (i and r['tick']<=samples[i-1]['tick']):
            raise ValueError('invalid exposure order')
        candidate = r.get('candidate')
        track = r['track']
        if candidate is None:
            counts['no_candidate' if track is not None else 'missed'] += 1
            last = None
            continue
        if track is None or r.get('twin_gap') is None:
            raise ValueError('missing track or twin score')
        margins.append(r['twin_gap'])
        if last and last[0]==track:
            counts['adjacent'] += 1
            counts['switches'] += int(candidate!=last[1])
        current = track,candidate
        streak = streak+1 if last==current else 1
        last = current
        side = 'right' if candidate==actor else 'wrong'
        counts[side] += 1
        counts[side+'_longest'] = max(counts[side+'_longest'],streak)
        if r['prediction']:
            if r['prediction']!=candidate:
                raise ValueError('inconsistent published type')
            counts[side+'_published'] += 1
        else:
            counts[side+'_withheld'] += 1
            if streak>=90:
                counts[side+'_withheld_90plus'] += 1
    return dict(ticks=len(samples),gap50=quantile(margins,50),**{k:counts[k] for k in (
        'missed','no_candidate','adjacent','switches','right','wrong','right_longest','wrong_longest',
        'right_published','wrong_published','right_withheld','wrong_withheld',
        'right_withheld_90plus','wrong_withheld_90plus')})


def compare(folders):
    groups = defaultdict(lambda:defaultdict(dict))
    settings = {}
    for arm in ARMS:
        for folder in folders[arm]:
            for meta,_,data in study(folder):
                key = meta['actor'],meta['phase']
                passes = groups[key][arm]
                signature = config(folder,*key)
                if settings.setdefault(arm,signature)!=signature or meta['coat'] in passes:
                    raise ValueError('duplicate finish or inconsistent setup')
                passes[meta['coat']] = data
    if set(groups)!=set(product(AIRFRAMES,PASSES)) or set(settings)!=set(ARMS):
        raise ValueError('incomplete sweep comparison')
    validate(settings['rank'],settings['slow'],'sweep')
    validate(settings['slow'],settings['slow_search'],'outline')
    shifts,leaders = [],[]
    for (actor,phase),arms in sorted(groups.items()):
        for row in matched_response(arms,ARMS,ARMS[1:]):
            shifts.append(dict(actor=actor,phase=phase,**row))
        for arm,passes in arms.items():
            for coat,samples in passes.items():
                leaders.append(dict(actor=actor,phase=phase,arm=arm,coat=coat,**persistence(actor,samples)))
    return shifts,leaders


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    for arm in ARMS:
        p.add_argument('--'+arm.replace('_','-'),nargs='+',required=True)
    a = p.parse_args()
    dest = ROOT/a.name
    if dest.exists() or not a.name.isidentifier() or not all(
            k.isidentifier() for arm in ARMS for k in getattr(a,arm)):
        p.error('use local replay names and a new output')
    shifts,leaders = compare({arm:[ROOT/k for k in getattr(a,arm)] for arm in ARMS})
    dest.mkdir(exist_ok=False)
    table(dest/'shifts.csv',shifts)
    table(dest/'leaders.csv',leaders)
    for arm in ARMS:
        block = [r for r in leaders if r['arm']==arm]
        print(arm,*(sum(r[k] for r in block) for k in ('right_published','wrong_published',
                    'right_withheld_90plus','wrong_withheld_90plus','switches')))


if __name__=='__main__':
    main()
