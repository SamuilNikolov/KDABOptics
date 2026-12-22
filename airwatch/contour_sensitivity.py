"""Compare Diamond score shifts on identical ticks across three foreground models."""
import argparse
from collections import defaultdict
from itertools import product

import numpy as np

from .contour_baseline import paired_settings
from .contour_replay import ARMS,digest,recipes
from .material_trials import AIRFRAMES,COATS,PASSES
from .motion_delta import settings
from .paint_limits import study
from .paint_response import quantile
from .recordings import read
from .score import table
from .weather_data import ROOT


MODELS = ('Edge',*ARMS)
PAINTS = COATS[1:-1]


def compare(groups):
    """Score shifts and published answers have separate common-support criteria."""
    yield from matched_response(groups,MODELS,MODELS)


def matched_response(groups,arms,geometry_arms):
    """Require shared localization only for arms that use the same detector."""
    if (not arms or not geometry_arms or not set(geometry_arms)<=set(arms) or
            set(groups)!=set(arms) or any(set(g)!=set(COATS) for g in groups.values())):
        raise ValueError('expected three models and five material passes per model')
    stock = groups[arms[0]]['stock']
    if not stock or len(set(r['tick'] for r in stock))!=len(stock):
        raise ValueError('expected unique aligned exposures')
    for arm in arms:
        for coat in COATS:
            baseline = groups[geometry_arms[0]][coat]
            if len(baseline)!=len(stock):
                raise ValueError('unequal material pass lengths')
            for i,(ref,row) in enumerate(zip(baseline,groups[arm][coat],strict=True)):
                if (row['frame']!=i or row['tick']!=stock[i]['tick'] or
                        row['projected_px']!=stock[i]['projected_px']):
                    raise ValueError('different timing or projected size')
                if arm in geometry_arms and any(row.get(k)!=ref.get(k) for k in
                       ('track','width_px','rechecked','center_px','anchor_px','angle_deg')):
                    raise ValueError('geometry differs between foreground models')
                if row.get('twin_gap') is not None and not np.isfinite(row['twin_gap']):
                    raise ValueError('invalid twin margin')
    # Only compare signed scores when all fifteen measurements are available.
    scores = [i for i in range(len(stock)) if all(g[c][i].get('twin_gap') is not None
                                                for g in groups.values() for c in COATS)]
    direct = [i for i in scores if not any(g[c][i]['rechecked'] for g in groups.values() for c in COATS)]
    controls = [i for i in range(len(stock)) if all(g[c][i]['outcome']=='correct'
                                                 for g in groups.values() for c in ('stock','repeat'))]
    for arm in arms:
        data = groups[arm]
        for coat in PAINTS:
            outcomes = [data[coat][i]['outcome'] for i in controls]
            counts = {k:outcomes.count(k) for k in ('correct','wrong','missed','abstained')}
            if sum(counts.values())!=len(controls):
                raise ValueError('invalid published answer')
            row = dict(arm=arm,coat=coat,ticks=len(stock),both_controls_all_models=len(controls),**counts)
            for name,indices in [('common',scores),('direct',direct)]:
                def gaps(c):
                    return np.array([data[c][i]['twin_gap'] for i in indices])
                a,b,p = map(gaps,('stock','repeat',coat))
                delta = p-(a+b)/2
                positive = (a>0)&(b>0)
                values = dict(n=len(indices),control_positive=int(positive.sum()),
                              reversed=int((positive & (p<0)).sum()),
                              repeat_abs50=quantile(abs(b-a),50),
                              shift50=quantile(delta,50),abs50=quantile(abs(delta),50),
                              abs95=quantile(abs(delta),95))
                row.update({name+'_'+k:v for k,v in values.items()})
            yield row


def report(name):
    manifest = recipes(name)
    trials = defaultdict(lambda:defaultdict(dict))
    configs = {}
    for arm in MODELS:
        runs = ('SustainLand811','SustainHD811') if arm=='Edge' else (name+arm+'Land',name+arm+'Departure')
        for run in runs:
            folder = ROOT/run
            config = settings(read(folder/'params.json'),None)
            if configs.setdefault(arm,config)!=config:
                raise ValueError('inconsistent configuration within model')
            for meta,stats,data in study(folder):
                passes = trials[meta['actor'],meta['phase']][arm]
                if meta['coat'] in passes or stats['visible']!=540:
                    raise ValueError('duplicate or truncated material pass')
                passes[meta['coat']] = data
    paired_settings(configs['Edge'],[configs[a] for a in ARMS],manifest,digest(ROOT/'Edge811/mask.onnx'))
    if set(trials)!=set(product(AIRFRAMES,PASSES)):
        raise ValueError('incomplete Diamond study')
    return [dict(actor=actor,phase=phase,**row) for (actor,phase),groups in sorted(trials.items())
            for row in compare(groups)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('experiment')
    args = p.parse_args()
    if not args.experiment.isidentifier():
        p.error('use a local experiment name')
    out = ROOT/(args.experiment+'Sensitivity')
    if out.exists():
        p.error('sensitivity output already exists')
    results = report(args.experiment)
    out.mkdir(exist_ok=False)
    table(out/'sensitivity.csv',results)
    for arm in MODELS:
        group = [r for r in results if r['arm']==arm]
        print(arm,*(sum(r[k] for r in group) for k in ('both_controls_all_models','correct','wrong',
                                                        'missed','abstained','direct_reversed')))


if __name__=='__main__':
    main()
