"""Cross-check two development audits and compare seven recipes on identical trials."""
import argparse
from itertools import combinations,product
from pathlib import Path
from tempfile import TemporaryDirectory

from . import broad_audit,recipe_repeat
from .reserve_protocol import digest,write_once
from .score import table
from .seed_stability import FAMILIES,SUBSETS
from .weather_data import ROOT

ALL = (*FAMILIES,'Broad')
SOURCES = ('rain','tail','body')
FIELDS = ('n','correct','wrong','missed','withheld')
EDITS = ('paired','switches','changed','gained','lost')


def canonical(row):
    source = row.get('source',row.get('area','rain'))
    key = row['family'],row['seed'],row['actor'],row['phase'],source
    names = dict(withheld='abstained',gained='gained_calls',lost='lost_calls')
    fields = FIELDS if source=='rain' else FIELDS+EDITS
    counts = {k:row[k] if k in row else row[names[k]] for k in fields}
    n = counts['n']
    if (n<=0 or any(not 0<=v<=n for v in counts.values())
            or sum(counts[k] for k in FIELDS[1:])!=n):
        raise ValueError('inconsistent outcome counts')
    if source!='rain' and (counts['switches']>counts['paired'] or
            counts['changed']!=sum(counts[k] for k in ('gained','lost','switches')) or
            counts['paired']+counts['gained']!=counts['correct']+counts['wrong']):
        raise ValueError('inconsistent repaint counts')
    return key,counts


def matrix(rows,wide,seeds):
    if len(seeds)<2 or len(set(seeds))!=len(seeds):
        raise ValueError('use distinct repeated training seeds')
    combined = {}
    for samples,families in [(rows,FAMILIES),(wide,(*broad_audit.CONTROLS,'Broad'))]:
        keys = set()
        for row in samples:
            key,counts = canonical(row)
            if key in keys or (key in combined and combined[key]!=counts):
                raise ValueError('duplicate or conflicting result')
            keys.add(key)
            combined[key] = counts
        expected = {(f,s,a,p,k) for f,s,(a,p),k in product(families,seeds,SUBSETS,SOURCES)}
        if keys!=expected:
            raise ValueError('unexpected recipe, seed or experiment')
    return combined


def dominates(a,b):
    """Higher correct coverage and fewer errors are preferred, with at least one strict gain."""
    return (a['correct']>=b['correct'] and a['wrong']<=b['wrong'] and
            (a['correct'],a['wrong'])!=(b['correct'],b['wrong']))


def comparison(index,seeds,actor,phase,source):
    samples = {family:[index[family,s,actor,phase,source] for s in seeds] for family in ALL}
    if len({r['n'] for batch in samples.values() for r in batch})!=1:
        raise ValueError('unequal opportunities')
    scope = dict(actor=actor,phase=phase,source=source,seeds=' '.join(map(str,seeds)))
    totals,pairs = [],[]
    for family,batch in samples.items():
        counts = {k:sum(r[k] for r in batch) for k in batch[0]}
        calls = counts['correct']+counts['wrong']
        efficient = sum(not any(dominates(samples[other][i],r) for other in ALL) for i,r in enumerate(batch))
        totals.append(dict(**scope,family=family,**counts,
                           typed_pct=round(100*calls/counts['n'],4),
                           correct_pct=round(100*counts['correct']/counts['n'],4),
                           wrong_pct=round(100*counts['wrong']/counts['n'],4),
                           error_among_calls_pct=round(100*counts['wrong']/calls,4) if calls else None,
                           undominated_seeds=efficient))
    for a,b in combinations(ALL,2):
        outcomes = dict(a_better=0,b_better=0,tradeoff=0,tie=0)
        for left,right in zip(samples[a],samples[b],strict=True):
            if dominates(left,right):
                outcomes['a_better'] += 1
            elif dominates(right,left):
                outcomes['b_better'] += 1
            elif left['correct']==right['correct'] and left['wrong']==right['wrong']:
                outcomes['tie'] += 1
            else:
                outcomes['tradeoff'] += 1
        pairs.append(dict(**scope,a=a,b=b,**outcomes))
    return totals,pairs


def study(seeds):
    baseline = recipe_repeat.study(ROOT,seeds)
    width = broad_audit.study(seeds)
    index = matrix(baseline['samples'],width['rain']+width['paint'],seeds)
    totals,pairs = [],[]
    groups = [('all',seeds),('through_818',[s for s in seeds if s<=818]),('after_818',[s for s in seeds if s>818])]
    for cohort,subset in groups:
        if not subset or (cohort!='all' and len(subset)==len(seeds)):
            continue
        for (actor,phase),source in product(SUBSETS,SOURCES):
            t,p = comparison(index,subset,actor,phase,source)
            totals.extend(dict(cohort=cohort,**r) for r in t)
            pairs.extend(dict(cohort=cohort,**r) for r in p)
    return dict(totals=totals,pairs=pairs,persistence=width['persistence'],width=width['effects'],
                timing=width['timing'],recipe=baseline['deltas'])


def publish(dest,seeds):
    if dest.exists():
        raise ValueError('use a fresh local destination')
    report = study(seeds)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp)/'report'
        stage.mkdir()
        for key,rows in report.items():
            table(stage/(key+'.csv'),rows)
        code = (Path(__file__),Path(recipe_repeat.__file__),Path(broad_audit.__file__))
        write_once(stage/'receipt.json',dict(seeds=seeds,code={p.name:digest(p) for p in code},
                   tables={p.name:digest(p) for p in stage.glob('*.csv')}))
        stage.rename(dest)
    return report


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('seeds',type=int,nargs='+')
    args = parser.parse_args()
    if not args.name.isidentifier():
        parser.error('provide a local name')
    for row in publish(ROOT/args.name,sorted(args.seeds))['totals']:
        if row['cohort']=='all' and row['actor']=='all' and row['source']=='rain':
            print(*(row[k] for k in ('family','n','correct','wrong','missed','withheld','undominated_seeds')))
