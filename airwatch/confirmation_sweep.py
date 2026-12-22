"""Evaluate causal track confirmation from saved observations and a separate association audit."""
import argparse
from collections import Counter,defaultdict
import csv

from .recheck import confirm
from .recordings import read
from .replay_delta import load
from .score import table
from .weather_data import ROOT

THRESHOLDS = (0,4,6,8,10,12,15)


def observations(frames):
    counts = {}
    seen = set()
    for frame in frames:
        for item in frame['observations']:
            k = frame['frame'],item['track']
            if k in seen or 'independent_hits' in item:
                raise ValueError('expected unique observations without prior confirmation')
            seen.add(k)
            # No labels or reference positions are consulted to count hits.
            n = confirm(item,counts,0)
            yield k,n,item['visual_model'],frame['t']


def audit(folder,group,verify=None):
    clips,_,_ = load(folder,group)
    references = defaultdict(dict)
    with (folder/'associations.csv').open(encoding='utf8') as f:
        for r in csv.DictReader(f):
            key = r['clip'].replace('/','_')
            k = int(r['frame']),int(r['track'])
            if k in references[key]:
                raise ValueError('duplicate audit entry')
            references[key][k] = r
    summary = {threshold:Counter() for threshold in THRESHOLDS}
    delays = defaultdict(list)
    for key,clip in clips.items():
        first = {}
        frames = read(folder/(key+'.json'))
        check = {}
        if verify:
            for f in read(verify/(key+'.json')):
                for o in f['observations']:
                    if (f['frame'],o['track']) in check:
                        raise ValueError('duplicate confirmation result')
                    check[f['frame'],o['track']] = o
        for k,n,label,t in observations(frames):
            ref = references[key].pop(k)
            if (label or '')!=ref['visual']:
                raise ValueError('association audit is stale')
            if verify:
                guarded = check.pop(k)
                if (guarded['independent_hits']!=n or
                        guarded['visual_model']!=(label if n>=10 else None)):
                    raise ValueError('different live confirmation result')
            if not label:
                continue
            for threshold,c in summary.items():
                if n<threshold:
                    continue
                category = ref['match']
                if category=='target':
                    if label==clip['actor']:
                        first.setdefault(threshold,t)
                        c['correct']+=1
                    else:
                        c['wrong']+=1
                else:
                    c[category]+=1
        if references[key] or check:
            raise ValueError('missing exposure')
        if 0 in first:
            for threshold,t in first.items():
                delays[threshold].append(t-first[0])
    total = sum(int(r['frames']) for r in clips.values())
    found = sum(int(r['found']) for r in clips.values())
    for threshold,c in summary.items():
        waits = delays[threshold]
        yield dict(name=folder.name,group=group,confirmations=threshold,visible=total,
                   missed=total-found,abstained=found-c['correct']-c['wrong'],
                   correct=c['correct'],wrong=c['wrong'],secondary_calls=c['secondary'],
                   duplicate_calls=c['duplicate'],edge_calls=c['edge'],unexplained_calls=c['unexplained'],
                   clips=len(clips),clips_with_correct=len(waits),
                   max_extra_wait_ms=round(1000*max(waits),2) if waits else None)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('run')
    p.add_argument('--group',choices=('WX_Heavy','M4','M6'),default='WX_Heavy')
    p.add_argument('--verify-ten',help='direct replay with ten confirmations on identical images')
    a = p.parse_args()
    if not all(k.isidentifier() for k in (a.name,a.run,a.verify_ten or 'none')):
        p.error('use local experiment names')
    rows = list(audit(ROOT/a.run,a.group,ROOT/a.verify_ten if a.verify_ten else None))
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    table(folder/'support.csv',rows)
    for r in rows:
        print(r['confirmations'],r['correct'],r['wrong'],r['unexplained_calls'],r['max_extra_wait_ms'])


if __name__=='__main__':
    main()
