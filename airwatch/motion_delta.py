"""Compare paired material replays where only primary motion scaling may differ."""
import argparse
from collections import defaultdict
import math

from .decision_timeline import rows
from .material_trials import AIRFRAMES,PASSES,COATS
from .paint_limits import study
from .paint_pairs import compare
from .recordings import read
from .score import table
from .weather_data import ROOT


def geometry(frames):
    for f in frames:
        yield f['frame'],f['t'],[(o['track'],o['center_px'],o['anchor_px'],o['width_px'],
                                  o['height_px'],o['ray_enu'],o.get('rechecked',False))
                                 for o in f['observations']]


def check_tracks(base,other):
    count = 0
    for a,b in zip(geometry(base),geometry(other),strict=True):
        if a!=b:
            raise ValueError('different detections, clocks or tracking geometry')
        count += len(a[-1])
    return count


def settings(p,ratio):
    cfg = dict(p)
    for k in ('name','actors','phases'):
        cfg.pop(k)
    if cfg.pop('motion_scale',None)!=ratio or not cfg['pair'] or cfg['crop_mode']!='polarity':
        raise ValueError('expected matching motion calibration and paired polarity models')
    return cfg


def gather(folders,ratio):
    trials,clips,paths = {},{},{}
    signature = None
    for folder in folders:
        cfg = settings(read(folder/'params.json'),ratio)
        if signature is not None and cfg!=signature:
            raise ValueError('different processing settings')
        signature = cfg
        timing = {(r['actor'],r['phase'],r['coat']):r for r in rows(folder,'matched.csv')}
        for meta,stats,frames in study(folder):
            actor,phase,coat = key = meta['actor'],meta['phase'],meta['coat']
            if key in paths:
                raise ValueError('duplicate trial')
            paths[key] = folder/('_'.join(key)+'.json')
            trials[actor,phase,'published',coat] = [(r['tick'],r['track'],r['prediction']) for r in frames]
            record = timing[key]
            clips[key] = dict(correct=stats['correct'],wrong=stats['wrong'],missed=stats['missed'],
                              abstained=stats['abstained'],compute95_ms=float(record['ms95']),
                              over_budget=int(record['over_30hz_budget']))
    if set(paths)!={(a,p,c) for a in AIRFRAMES for p in PASSES for c in COATS}:
        raise ValueError('expected all twenty physical paint trials')
    return signature,trials,paths,clips


def paired_results(left,right,metadata):
    """Call only after checking the allowed difference in replay configurations."""
    _,source,x,before = left
    _,variant,y,after = right
    observations = defaultdict(int)
    detail = []
    for key in sorted(x):
        actor,phase,coat = key
        n = check_tracks(read(x[key]),read(y[key]))
        observations[actor,phase] += n
        row = dict(actor=actor,phase=phase,coat=coat,**metadata,observations=n)
        for side,data in [('base',before),('variant',after)]:
            row.update({side+'_'+k:value for k,value in data[key].items()})
        detail.append(row)
    totals = []
    for r in compare(source,variant):
        key = r['actor'],r['phase']
        totals.append(dict(**r,**metadata,observations=observations[key]))
    return totals,detail


def report(base,other,ratio):
    if not math.isfinite(ratio) or ratio<=0:
        raise ValueError('invalid calibration')
    left = gather(base,None)
    right = gather(other,ratio)
    if left[0]!=right[0]:
        raise ValueError('only motion normalization may change')
    return paired_results(left,right,dict(motion_scale=ratio))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('calibration')
    p.add_argument('--base',nargs='+',required=True)
    p.add_argument('--variant',nargs='+',required=True)
    a = p.parse_args()
    if not all(k.isidentifier() for k in (a.name,a.calibration,*a.base,*a.variant)):
        p.error('use local experiment names')
    ratio = read(ROOT/a.calibration/'motion.json')['motion_scale']
    totals,detail = report([ROOT/k for k in a.base],[ROOT/k for k in a.variant],ratio)
    out = ROOT/a.name
    out.mkdir(exist_ok=False)
    table(out/'paired.csv',totals)
    table(out/'clips.csv',detail)
    for r in totals:
        print(r['actor'],r['phase'],'correct',r['base_correct'],r['variant_correct'],
              'wrong',r['base_wrong'],r['variant_wrong'],'all finishes',r['base_all_correct'],r['variant_all_correct'])


if __name__=='__main__':
    main()
