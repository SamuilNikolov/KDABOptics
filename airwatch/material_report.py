"""Compare complete stepped Diamond screens, separating paint changes from repeat noise."""
import argparse
import csv
from itertools import product
import json
from collections import defaultdict

from .material_trials import AIRFRAMES, PASSES, COATS
from .weather_data import ROOT
from .score import table

FIELDS = ('segment','head','mode','sweep')
FLIGHTS = set(product(AIRFRAMES,PASSES))


def count(rows,key):
    return sum(int(r[key]) for r in rows)


def breakdown(rows):
    """Partition every visible exposure. Abstentions include only localized targets."""
    n,found,called,right = (count(rows,k) for k in ('visible','found','answered','correct'))
    if not (0<=right<=called<=found<=n and n>0):
        raise ValueError('inconsistent decision counts')
    return dict(exposures=n,missed=n-found,abstained=found-called,
                correct=right,wrong=called-right)


def combine(flights):
    if set(flights)!=FLIGHTS:
        raise ValueError('need both maneuvers for both Diamonds')
    totals,rows = [],[]
    for flight,(s,coats) in sorted(flights.items()):
        if set(coats)!=set(COATS):
            raise ValueError('missing material condition')
        for r in coats.values():
            breakdown([r])
            if not (r['visible']==r['matched']==s['visible']):
                raise ValueError('different exposure counts')
        d = breakdown(list(coats.values()))
        if (d['exposures'],d['correct'],d['wrong'])!=tuple(int(s[k]) for k in ('total','correct','wrong')):
            raise ValueError('inconsistent summary')
        totals.append(s)
        rows.extend(coats.values())
    result = breakdown(rows)
    for k in ('visible','all_correct','stable_wrong','both_controls_correct',
              'variant_error_after_controls','variant_missing_only_after_controls'):
        result[k] = count(totals,k)
    for actor in AIRFRAMES:
        d = breakdown([r for r in rows if r['actor']==actor])
        result.update({actor+'_'+k:v for k,v in d.items()})
    for label,subset in [('repeat',('repeat',)),('variants',COATS[1:-1])]:
        a = [r for r in rows if r['coat'] in subset]
        for field in ('matched','paired','switches','detection_changes','acceptance_changes'):
            result[label+'_'+field] = count(a,field)
    return result


def read_csv(folder,name):
    with (folder/(name+'.csv')).open(encoding='utf8') as f:
        return list(csv.DictReader(f))


def key(row):
    return tuple(row[k] for k in FIELDS),(row['actor'],row['phase'])


def collect(folders):
    grouped = defaultdict(dict)
    manifest = {}
    versions = {}
    takes = set()
    for folder in folders:
        info = json.loads((folder/'inputs.json').read_text(encoding='utf8'))
        takes.add(info['take'])
        conditions = defaultdict(dict)
        for r in read_csv(folder,'conditions'):
            subset = conditions[key(r)]
            if r['coat'] in subset:
                raise ValueError('duplicate finish')
            subset[r['coat']] = r
        for r in read_csv(folder,'stability'):
            config,flight = key(r)
            sig = (info['version'],info['models'][r['head']],info['detector'])
            if (versions.setdefault(config,sig)!=sig or r['sweep']!=info['sweep']
                    or flight in grouped[config]):
                raise ValueError('incompatible or repeated screen')
            grouped[config][flight] = r,conditions.pop((config,flight))
        if conditions or len(takes)!=1:
            raise ValueError('unmatched conditions or mixed takes')
        manifest[folder.name] = info
    if not grouped:
        raise ValueError('empty screen')
    rows = [dict(detector=versions[c][2],**dict(zip(FIELDS,c)),**combine(grouped[c]))
            for c in sorted(grouped)]
    return rows,manifest


def direct(folders):
    """Compare direct end-to-end trials on identical stepped exposures."""
    manifest = {}
    results = []
    expected = None
    for folder in folders:
        params = json.loads((folder/'params.json').read_text(encoding='utf8'))
        if not (params['stepped'] and params['clock']=='grid' and params['hz']==30 and params['skew_ms']==2):
            raise ValueError('expected a 30 Hz stepped grid with 2 ms tolerance')
        manifest[folder.name] = params
        ticks = read_csv(folder,'ticks')
        ids = {(r['actor'],r['phase'],r['coat'],r['take'],r['frame'],r['tick'],r['scene_s']) for r in ticks}
        if expected is None:
            expected = ids
        if ids!=expected or len(ids)!=len(ticks):
            raise ValueError('different or duplicate stepped exposures')
        conditions = defaultdict(dict)
        matched = read_csv(folder,'matched')
        for r in matched:
            flight = r['actor'],r['phase']
            if r['coat'] in conditions[flight]:
                raise ValueError('duplicate finish')
            conditions[flight][r['coat']] = r
        flights = {}
        for r in read_csv(folder,'stability'):
            flight = r['actor'],r['phase']
            if flight not in conditions or flight in flights:
                raise ValueError('missing or repeated pass')
            d = breakdown(list(conditions[flight].values()))
            r.update(total=d['exposures'],correct=d['correct'],wrong=d['wrong'])
            flights[flight] = r,conditions[flight]
        totals = combine(flights)
        if len(ticks)!=totals['exposures'] or set(conditions)!=FLIGHTS:
            raise ValueError('incomplete stepped trial')
        results.append(dict(run=folder.name,history_s=params.get('history',1.2),
                            recheck=params.get('recheck',False),confirmations=params.get('confirmations',0),
                            clutter_check=params.get('clutter_check',False),
                            worst_clip_p95_ms=max(float(r['ms95']) for r in matched),**totals))
    return results,manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('runs',nargs='+')
    p.add_argument('--direct',action='store_true',help='use uncached material_cadence results')
    a = p.parse_args()
    if not all(k.isidentifier() for k in [a.name,*a.runs]):
        p.error('use local experiment identifiers')
    rows,manifest = (direct if a.direct else collect)([ROOT/k for k in a.runs])
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    table(folder/'comparison.csv',rows)
    (folder/'screens.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
    for row in rows:
        label = row['run'] if a.direct else ' '.join(row[k] for k in ('head','mode','sweep'))
        print(label,row['all_correct'],'of',row['visible'],
              'all finishes correct,',row['wrong'],'wrong of',row['exposures'])


if __name__=='__main__':
    main()
