"""Compare outline heads on the same native sensor, motion tracks and five paint passes."""
import argparse
import numpy as np

from .decision_age import study
from .material_cadence import stability
from .material_trials import COATS
from .recordings import read
from .score import table
from .weather_data import ROOT


def collect(folders):
    runs = {}
    recipe = None
    for f in folders:
        p = read(f/'params.json')
        p.setdefault('startup_margin',False)
        p.setdefault('retain',False)
        p.setdefault('reference_sweep',False)
        p.setdefault('edge',1280)
        p.setdefault('normalize',False)
        if p['edge']==1280:
            p.pop('reference_gates',None)
        for name in ('name','actors','phases'):
            p.pop(name)
        if recipe is not None and p!=recipe:
            raise ValueError('inconsistent model or sensor within a comparison arm')
        recipe = p
        list(study(f,trials=runs))
    return runs,recipe


def metrics(series,actor):
    """Rows are stock, three paints, and a second stock render."""
    if series.ndim!=2 or series.shape[0]!=len(COATS) or not series.shape[1]:
        raise ValueError('expected five finishes with matched ticks')
    labels = dict(zip(COATS,series))
    audit = stability(actor,'',labels)
    wrong = (series!='') & (series!=actor)
    changes = series[1:]!=series[0]
    return dict(correct=int((series==actor).sum()),wrong=int(wrong.sum()),
                all_correct=audit['all_correct'],controls_correct=audit['both_controls_correct'],
                paint_wrong_with_controls=audit['variant_error_after_controls'],
                paint_missing_with_controls=audit['variant_missing_only_after_controls'],
                repeat_changes=int(changes[-1].sum()),paint_changes=int(changes[:-1].sum()))


def compare(base,variant):
    if not base or base.keys()!=variant.keys():
        raise ValueError('expected matching passes')
    for actor,phase,rule in sorted({k[:3] for k in base}):
        key = actor,phase,rule
        labels = [[],[]]
        clock = None
        missing = 0
        for coat in COATS:
            k = (*key,coat)
            if k not in base:
                raise ValueError('missing finish')
            a,b = base[k],variant[k]
            times = [t for t,_,_ in a]
            if (not times or (clock is not None and clock!=times)
                    or [(t,i) for t,i,_ in a]!=[(t,i) for t,i,_ in b]):
                raise ValueError('clocks or localized tracks differ')
            clock = times
            missing += sum(i is None for _,i,_ in a)
            for out,run in zip(labels,[a,b]):
                out.append([label for _,_,label in run])
        x,y = map(np.asarray,labels)
        row = dict(actor=actor,phase=phase,rule=rule,ticks=len(clock),exposures=x.size,missed=missing)
        for prefix,series in [('base',x),('variant',y)]:
            row.update({prefix+'_'+k:v for k,v in metrics(series,actor).items()})
            row[prefix+'_abstained'] = int((series=='').sum())-missing
        row.update(gained=int(((x!=actor)&(y==actor)).sum()),lost=int(((x==actor)&(y!=actor)).sum()),
                   new_errors=int((((x=='')|(x==actor))&(y!='')&(y!=actor)).sum()),
                   removed_errors=int(((x!='')&(x!=actor)&((y==actor)|(y==''))).sum()))
        yield row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('--base',nargs='+',required=True)
    p.add_argument('--variant',nargs='+',required=True)
    a = p.parse_args()
    if not all(k.isidentifier() for k in [a.name,*a.base,*a.variant]):
        p.error('use local experiment identifiers')
    (base,b),(variant,v) = [collect([ROOT/k for k in names]) for names in (a.base,a.variant)]
    if b.pop('outline')==v.pop('outline') or b!=v:
        raise ValueError('only the primary outline head may differ')
    data = list(compare(base,variant))
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    table(folder/'paired.csv',[dict(base='+'.join(a.base),variant='+'.join(a.variant),**r) for r in data])
    for r in data:
        if r['rule'] in ('baseline','ramp'):
            print(r['actor'],r['phase'],r['rule'],'correct',r['base_correct'],r['variant_correct'],
                  'wrong',r['base_wrong'],r['variant_wrong'],'consistent',r['base_all_correct'],r['variant_all_correct'])


if __name__=='__main__':
    main()
