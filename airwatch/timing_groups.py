"""Keep matched weather repeats and common timing draws intact across methods."""
import numpy as np

from .passage_sensitivity import summarize


def layout(rows):
    cells={}
    for i,actor,start,sky in rows:
        key=actor,start
        if sky in cells.setdefault(key,{}):
            raise ValueError('duplicate weather repeat')
        cells[key][sky]=i
    if len(cells)<2:
        raise ValueError('too few passages')
    skies=sorted(next(iter(cells.values())))
    if any(sorted(x)!=skies for x in cells.values()):
        raise ValueError('missing weather repeats')
    order=[[cells[k][s] for s in skies] for k in sorted(cells)]
    if len(set(i for group in order for i in group))!=len(skies)*len(cells):
        raise ValueError('duplicate take')
    return order


def flags(y,shift):
    """Input axes are passage, weather, common draw and scored receipt."""
    if y.ndim!=4 or y.shape[-1]!=7 or not np.isin(y,[-1,0,1,2,3]).all():
        raise ValueError('unexpected confirmations')
    target=int(np.sign(shift)) if abs(shift)>=20 else 0
    right=(y==target).any(-1)
    wrong=((y!=target)&(y<=1)).any(-1)
    return dict(supported=(y!=3).any(-1),correct=right,wrong=wrong,
                correct_only=right&~wrong,opposite=(y==-target).any(-1) if target else wrong)


def multiplicities(seed,draws,repeats):
    """Each resampled column brings every passage, sky and paired outcome with it."""
    if draws<2 or repeats<2:
        raise ValueError('too few draws')
    return np.random.default_rng(seed).multinomial(draws,np.full(draws,1./draws),size=repeats)


def compare(a,b,active,weights):
    if (a.ndim!=3 or a.shape!=b.shape or a.shape!=active.shape
            or any(x.dtype.kind!='b' for x in (a,b,active)) or weights.ndim!=2
            or weights.shape[1]!=a.shape[-1]):
        raise ValueError('unmatched histories')
    counts={}
    for k,(x,y,mask) in enumerate(zip(a,b,active,strict=True)):
        counts[k]=[(int(mask.sum()),100*int((mask&x).sum()),100*int((mask&y).sum()))]
    result,rows=summarize(counts)
    # Quantify only the random timing/noise variation of the complete scheduled mean.
    # Never silently condition a replicate on changes to the set of eligible passages.
    low=high=None
    diff=np.where(active,b.astype(np.int8)-a,0)
    if active.all():
        totals=weights@diff.sum((0,1))
        low,high=map(float,np.round(np.quantile(100.*totals/a.size,[.025,.975]),5))
    result.update(gained=int((diff==1).sum()),lost=int((diff==-1).sum()),
                  retained=int((a&b&active).sum()),noise_low=low,noise_high=high)
    return result,rows,diff
