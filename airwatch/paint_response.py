"""Offline measurement of matched Diamond score shifts across physical paint changes."""
import argparse
from collections import Counter,defaultdict

import numpy as np

from .material_trials import COATS
from .paint_limits import study
from .score import table
from .sensor_delta import config
from .weather_data import ROOT


def quantile(values,q):
    return round(float(np.percentile(values,q)),6) if len(values) else None


def contrast(passes):
    """Compare every finish on the same exposure subset, including abstentions."""
    if set(passes)!=set(COATS) or not passes['stock']:
        raise ValueError('expected all five paint passes')
    stock,repeat = passes['stock'],passes['repeat']
    for data in passes.values():
        if len(data)!=len(stock) or any(r['frame']!=i or r['tick']!=stock[i]['tick']
                or r['projected_px']!=stock[i]['projected_px']
                for i,r in enumerate(data)):
            raise ValueError('inconsistent timing or reference projection')
    controls = [i for i,(a,b) in enumerate(zip(stock,repeat))
                if a['outcome']==b['outcome']=='correct']
    common = [i for i in range(len(stock)) if all(p[i].get('twin_gap') is not None
                                                 for p in passes.values())]
    direct = [i for i in common if not any(p[i]['rechecked'] for p in passes.values())]
    for coat in COATS:
        data = passes[coat]
        status = Counter(data[i]['outcome'] for i in controls)
        result = dict(coat=coat,visible=len(data),both_controls_correct=len(controls),
                      **{'conditional_'+k:status[k] for k in ('correct','wrong','missed','abstained')},
                      rechecks=sum(bool(r.get('rechecked')) for r in data))
        if sum(result['conditional_'+k] for k in ('correct','wrong','missed','abstained'))!=len(controls):
            raise ValueError('unknown outcome')
        for group,indices in [('common',common),('direct',direct)]:
            shifts = [data[i]['twin_gap']-stock[i]['twin_gap'] for i in indices]
            margins = [data[i]['twin_gap'] for i in indices]
            width = [100*(data[i]['width_px']-stock[i]['width_px'])/stock[i]['projected_px']
                     for i in indices]
            if not np.isfinite([shifts,margins,width]).all():
                raise ValueError('nonfinite evidence')
            stats = dict(n=len(indices),gap50=quantile(margins,50),
                         other_leads=sum(v<0 for v in margins),shift50=quantile(shifts,50),
                         abs_shift95=quantile(np.abs(shifts),95),width_shift_pct50=quantile(width,50))
            result.update({group+'_'+k:v for k,v in stats.items()})
        yield result


def collect(folders):
    trials = defaultdict(dict)
    reference = None
    for folder in folders:
        for meta,_,data in study(folder):
            key = meta['actor'],meta['phase']
            signature = config(folder,*key)
            if reference is not None and reference!=signature:
                raise ValueError('different models, take or processing settings')
            reference = signature
            if meta['coat'] in trials[key]:
                raise ValueError('duplicate finish')
            trials[key][meta['coat']] = data
    for (actor,phase),passes in sorted(trials.items()):
        for row in contrast(passes):
            yield dict(actor=actor,phase=phase,**row)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('runs',nargs='+')
    a = p.parse_args()
    if not all(n.isidentifier() for n in (a.name,*a.runs)):
        p.error('expected local experiment identifiers')
    rows = list(collect([ROOT/name for name in a.runs]))
    out = ROOT/a.name
    out.mkdir(exist_ok=False)
    table(out/'response.csv',rows)
    for r in rows:
        print(r['actor'],r['phase'],r['coat'],r['common_shift50'],r['direct_shift50'],
              'withheld',r['conditional_abstained'],'of',r['both_controls_correct'])


if __name__=='__main__':
    main()
