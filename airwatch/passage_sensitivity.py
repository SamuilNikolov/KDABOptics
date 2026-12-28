"""Compute equal-passage and leave-one-passage-out differences using public sufficient statistics."""
import argparse
from collections import defaultdict
import csv
from hashlib import sha256
from pathlib import Path
from statistics import mean

from .check_weather_grid import CONFIGS,PAIRS,PASSAGE,ROOT,SKIES,check,check_pair,read

SOURCES=('weather_layout.csv','weather_grid_scores.csv','weather_grid_contrasts.csv','weather_model_pairs.csv')
LABELS=[*PAIRS,'along_m','vertical_m','speed_mps']


def totals(r,measure):
    if measure in PAIRS:
        n=r['draws' if measure in ('plus40','minus40') else 'scheduled']
        both=r[measure+'_both']
        return n,100*(both+r[measure+'_lost']),100*(both+r[measure+'_gained'])
    # Mean errors must first be weighted by the number of shared estimates.
    n=r['positions_both']
    return n,n*(r['before_mae_'+measure] or 0.),n*(r['after_mae_'+measure] or 0.)


def summarize(records):
    """Pool within passage, then compare methods with one vote per contributing passage."""
    contributions={}
    for key,parts in records.items():
        n,a,b=map(sum,zip(*parts,strict=True))
        if n:
            contributions[key]=(n,a/n,b/n)
    n=sum(row[0] for row in contributions.values())
    changes={k:b-a for k,(_,a,b) in contributions.items()}
    left=[a for _,a,b in contributions.values()]
    right=[b for _,a,b in contributions.values()]
    def rounded(v):
        return None if v is None else round(v,5)
    def weighted(i):
        return rounded(sum(row[i]*row[0] for row in contributions.values())/n) if n else None
    typical=mean(changes.values()) if changes else None
    omitted={}
    for key in records:
        remaining=[v for k,v in changes.items() if k!=key]
        omitted[key]=mean(remaining) if remaining else None
    # Omitting a passage that contributed no shared estimates cannot move the estimate.
    bounds=[value for key,value in omitted.items() if key in changes and value is not None]
    rows=[]
    for k in records:
        m,a,b=contributions.get(k,(0,None,None))
        rows.append(dict(passage=k,support=m,before=rounded(a),after=rounded(b),
                         delta=rounded(changes.get(k)),without_passage=rounded(omitted[k])))
    return dict(paired_units=n,contributing=len(changes),no_support=len(records)-len(changes),
                pooled_before=weighted(1),pooled_after=weighted(2),
                equal_before=rounded(mean(left)) if left else None,
                equal_after=rounded(mean(right)) if right else None,delta=rounded(typical),
                lower_without_one=rounded(min(bounds)) if bounds else None,
                upper_without_one=rounded(max(bounds)) if bounds else None,
                decreased=sum(v<0 for v in changes.values()),
                unchanged=sum(v==0 for v in changes.values()),
                increased=sum(v>0 for v in changes.values())),rows


def analyze(root=ROOT):
    check(root)
    raw=read(root/SOURCES[1],['profile','weather','grouping','value'])
    comparisons=read(root/SOURCES[2],['profile','before','after','config'])
    models=read(root/SOURCES[3],['weather','config'])
    if len(models)!=len(SKIES)*len(CONFIGS):
        raise ValueError('incomplete model comparison')
    for (sky,c),r in models.items():
        check_pair(r,raw['bundled',sky,'config',c],raw['guarded',sky,'config',c])
    groups={}
    for sky in ('all',*SKIES):
        groups['model',sky]=[(c,r) for (s,c),r in models.items() if s==sky or sky=='all']
    for sky in SKIES[1:]:
        groups['guarded_vs_noon',sky]=[(c,comparisons['guarded','high-noon',sky,c]) for c in CONFIGS]
    summary=[]
    details=[]
    digest=sha256()
    for path in SOURCES:
        digest.update((root/path).read_bytes().replace(b'\r\n',b'\n'))
    for (comparison,sky),cells in groups.items():
        if len(cells)!=(55 if sky=='all' else 11):
            raise ValueError('missing configuration')
        for key in LABELS:
            records=defaultdict(list)
            for c,r in cells:
                records[PASSAGE.get(c,c)].append(totals(r,key))
            metrics,rows=summarize(records)
            label=dict(comparison=comparison,sky=sky,measure=key,
                       unit='percentage_points' if key in PAIRS else 'm/s' if key=='speed_mps' else 'm')
            summary.append({**label,**metrics})
            for row in rows:
                details.append(dict(protocol='passage_influence_v1',source_sha256=digest.hexdigest(),
                                    **label,**row))
    return summary,details


def write(path,rows):
    with path.open('x',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def validate(root=ROOT):
    rows,_=analyze(root)
    with (root/'passage_sensitivity.csv').open(newline='') as stream:
        observed=list(csv.DictReader(stream,strict=True))
    if observed!=[{k:'' if v is None else str(v) for k,v in r.items()} for r in rows]:
        raise ValueError('reported passage comparisons changed')
    return len(rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,help='new local directory for regenerated rows')
    a=p.parse_args()
    if a.output:
        summary,details=analyze()
        a.output.mkdir()
        write(a.output/'passage_sensitivity.csv',summary)
        write(a.output/'omissions.csv',details)
        print('Created',len(summary),'aggregates and',len(details),'passage checks')
    else:
        print('Verified',validate(),'passage comparisons')


if __name__=='__main__':
    main()
