"""Check whether native anchor and silhouette sampling transfers across Full HD finishes."""
import argparse
from collections import defaultdict
from itertools import product

import numpy as np

from .decision_timeline import rows
from .material_trials import AIRFRAMES,COATS,PASSES
from .paint_limits import study
from .paint_pairs import compare
from .recordings import read
from .score import table
from .sensor_delta import angle_stats
from .weather_data import ROOT


def validate(left,right):
    """A matched normalized sweep, with only the two joint options changing."""
    configs = []
    for params,want in ((left,(None,None)),(right,('native','grid'))):
        cfg = dict(params)
        cfg.pop('name')
        if (cfg.pop('anchor_mode',None),cfg.pop('outline_sampling',None))!=want:
            raise ValueError('expected normalized and joint settings')
        if (tuple(sorted(cfg['actors']))!=tuple(sorted(AIRFRAMES)) or
                tuple(sorted(cfg['phases']))!=tuple(sorted(PASSES)) or
                not cfg['normalize'] or cfg['edge']!=1920 or not cfg['reference_gates']
                or cfg['sweep']!='rank' or not cfg['pair'] or cfg['crop_mode']!='polarity'):
            raise ValueError('expected both Diamonds, both phases and normalized paired Full HD replay')
        configs.append(cfg)
    if configs[0]!=configs[1]:
        raise ValueError('models, sensors or other options differ')


def audit_frames(base,variant,primary):
    """Anchor estimates can move. All track IDs and search boxes must agree."""
    counts = dict(observations=0,other=0,other_base_calls=0,other_variant_calls=0,
                  other_decision_changes=0)
    def box(o):
        return o['track'],o['center_px'],o['width_px'],o['height_px'],o.get('rechecked',False)
    for i,(a,b,p) in enumerate(zip(base,variant,primary,strict=True)):
        if (a['frame']!=i or b['frame']!=i or a['t']!=b['t'] or a['t']!=p['tick']):
            raise ValueError('inconsistent exposure times')
        x,y = a['observations'],b['observations']
        if (any(o['track'] is None for o in x) or [box(o) for o in x]!=[box(o) for o in y] or
                len({o['track'] for o in x})!=len(x) or
                (p['track'] is not None and not any(o['track']==p['track'] for o in x))):
            raise ValueError('different detection boxes or track IDs')
        for u,v in zip(x,y):
            counts['observations'] += 1
            if u['track']!=p['track']:
                counts['other'] += 1
                counts['other_base_calls'] += bool(u['visual_model'])
                counts['other_variant_calls'] += bool(v['visual_model'])
                counts['other_decision_changes'] += u['visual_model']!=v['visual_model']
    return counts


def bearings(a,b):
    series = np.array([a,b],dtype=float)
    if (series.ndim!=2 or not len(a) or np.any(series<0) or
            not np.array_equal(np.isnan(series[0]),np.isnan(series[1]))):
        raise ValueError('mismatched bearing samples')
    x,y = angle_stats(series)
    return dict(localized=x['paired'],base_deg50=x['paired_deg50'],variant_deg50=y['paired_deg50'],
                base_deg95=x['paired_deg95'],variant_deg95=y['paired_deg95'],
                improved=int((series[1]<series[0]).sum()),worsened=int((series[0]<series[1]).sum()))


def timing(folder):
    result = {}
    for r in rows(folder,'matched.csv'):
        key = r['actor'],r['phase'],r['coat']
        ms = float(r['ms95'])
        over = int(r['over_30hz_budget'])
        if (key in result or not np.isfinite(ms) or ms<=0 or not 0<=over<=540 or
                int(r['timed_frames'])!=540):
            raise ValueError('invalid replay timing')
        result[key] = dict(ms95=ms,over_budget=over)
    return result


def report(base,variant):
    folders = (base,variant)
    validate(*(read(f/'params.json') for f in folders))
    times = [timing(f) for f in folders]
    trials = [{},{}]
    clips = []
    errors = defaultdict(lambda:[[],[]])
    fields = ('correct','wrong','missed','abstained','withheld_candidate_wrong')
    for pair in zip(*(study(f,normalized=True) for f in folders),strict=True):
        meta = pair[0][0]
        actor,phase,coat = key = tuple(meta[k] for k in ('actor','phase','coat'))
        row = dict(actor=actor,phase=phase,coat=coat)
        raw = []
        for j,(details,stats,frames) in enumerate(pair):
            if (details['actor'],details['phase'],details['coat'])!=key:
                raise ValueError('mismatched clips')
            index = actor,phase,'published',coat
            if index in trials[j]:
                raise ValueError('duplicate finish')
            trials[j][index] = [(r['tick'],r['track'],r['prediction']) for r in frames]
            angles = [r.get('angle_deg',np.nan) for r in frames]
            errors[key][j] = angles
            errors[actor,phase][j].extend(angles)
            errors[()][j].extend(angles)
            prefix = ('base_','variant_')[j]
            row.update({prefix+k:stats[k] for k in fields})
            row.update({prefix+k:v for k,v in times[j][key].items()})
            raw.append(read(folders[j]/('_'.join(key)+'.json')))
        row.update(audit_frames(*raw,pair[0][2]))
        row.update(bearings(*errors[key]))
        clips.append(row)
    keys = set(product(AIRFRAMES,PASSES,COATS))
    if any(set(data)!=keys for data in times) or len(clips)!=len(keys):
        raise ValueError('expected all twenty matched clips')
    groups = []
    for r in compare(*trials):
        groups.append(dict(**r,**bearings(*errors[r['actor'],r['phase']])))
    summary = dict(base=base.name,variant=variant.name,**bearings(*errors[()]))
    for key in ('exposures','missed','gained','lost','new_errors','removed_errors'):
        summary[key] = sum(g[key] for g in groups)
    for side in ('base_','variant_'):
        for field in ('correct','wrong','abstained','all_correct','paint_changes','repeat_changes'):
            summary[side+field] = sum(g[side+field] for g in groups)
        summary[side+'over_budget'] = sum(r[side+'over_budget'] for r in clips)
        summary[side+'worst_clip_ms95'] = max(r[side+'ms95'] for r in clips)
    for key in ('observations','other','other_base_calls','other_variant_calls','other_decision_changes'):
        summary[key] = sum(r[key] for r in clips)
    if (summary['exposures']!=540*len(keys) or
            summary['localized']+summary['missed']!=summary['exposures'] or
            summary['localized']+summary['other']!=summary['observations']):
        raise ValueError('inconsistent localized and unmatched counts')
    return summary,groups,clips


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('base')
    p.add_argument('variant')
    a = p.parse_args()
    out = ROOT/a.name
    if not all(k.isidentifier() for k in vars(a).values()) or out.exists():
        p.error('provide local experiment names and a fresh destination')
    summary,groups,clips = report(ROOT/a.base,ROOT/a.variant)
    out.mkdir(exist_ok=False)
    table(out/'summary.csv',[summary])
    table(out/'groups.csv',groups)
    table(out/'clips.csv',clips)
    print(summary)


if __name__=='__main__':
    main()
