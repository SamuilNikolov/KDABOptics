"""Compare decisions on identical visible exposures within one development group."""
import argparse
from collections import Counter
import csv
from itertools import product

from .recordings import MODELS
from .score import table
from .weather_data import ROOT


def load(path,group):
    with (path/'summary.csv').open(encoding='utf8') as f:
        summary = [r for r in csv.DictReader(f) if r['clip'].startswith(group+'_')]
    keys = {r['clip'].replace('/','_'):r for r in summary}
    want = 10 if group=='WX_Heavy' else 5
    if len(summary)!=want or len(keys)!=want or set(r['actor'] for r in summary)!=set(MODELS):
        raise ValueError('incomplete group '+path.name+' '+group)
    if group=='WX_Heavy' and {(r['clip'].split('/')[0],r['actor']) for r in summary}!=set(
            product(('WX_Heavy_departure','WX_Heavy_landing'),MODELS)):
        raise ValueError('expected one landing and departure per type')
    if any(r['stride']!='1' or r['runway'] for r in summary):
        raise ValueError('expected full-rate visual-only replay')
    with (path/'tracks.csv').open(encoding='utf8') as f:
        records = [r for r in csv.DictReader(f) if r['clip'].startswith(group+'_')]
        tracks = {r['clip'].replace('/','_'):r for r in records}
    if len(records)!=len(keys) or tracks.keys()!=keys.keys():
        raise ValueError('audit required for all clips')
    decisions = {}
    with (path/'frames.csv').open(encoding='utf8') as f:
        for r in csv.DictReader(f):
            if r['clip'] not in keys:
                continue
            k = r['clip'],int(r['frame'])
            if k in decisions:
                raise ValueError('duplicate exposure')
            decisions[k] = ('miss' if r['found']=='False' else 'abstain' if r['visual_identified']=='False'
                            else 'right' if r['visual_correct']=='True' else 'wrong')
    totals = Counter((clip,label) for (clip,_),label in decisions.items())
    for k,r in keys.items():
        n,found,called,right = (int(r[field]) for field in ('frames','found','visual_identified','visual_correct'))
        if [totals[k,label] for label in ('miss','abstain','right','wrong')]!=[n-found,found-called,right,called-right]:
            raise ValueError('summary and exposures disagree')
    return keys,tracks,decisions


def transition(a,b):
    if not a or a.keys()!=b.keys():
        raise ValueError('different exposure sets')
    counts = Counter((v,b[k]) for k,v in a.items())
    if not (set(a.values())|set(b.values()))<={'miss','abstain','right','wrong'}:
        raise ValueError('unknown decision state')
    return {x+'_to_'+y:counts[x,y] for x,y in product(('miss','abstain','right','wrong'),repeat=2)}


def compare(paths,group):
    reference = None
    for path in paths:
        keys,tracks,decisions = load(path,group)
        models = {k:r['actor'] for k,r in keys.items()}
        if reference is None:
            reference,actors = decisions,models
        elif models!=actors:
            raise ValueError('different model or clip')
        for actor in ('all',*MODELS):
            selected = {k for k,m in models.items() if actor=='all' or actor==m}
            a,b = [{k:v for k,v in d.items() if k[0] in selected} for d in (reference,decisions)]
            changed = transition(a,b)
            hist = Counter(b.values())
            audits = {field:sum(int(tracks[k][field]) for k in selected) for field in
                      ('observations','secondary','secondary_calls','secondary_correct','edge','edge_calls',
                       'unexplained','unexplained_calls','duplicate','identity_changes')}
            audits['secondary_wrong'] = audits['secondary_calls']-audits['secondary_correct']
            yield dict(group=group,actor=actor,baseline=paths[0].name,run=path.name,visible=len(b),
                       correct=hist['right'],wrong=hist['wrong'],missed=hist['miss'],abstained=hist['abstain'],
                       worst_clip_p95_ms=max(float(keys[k]['ms95']) for k in selected),**audits,**changed)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('runs',nargs='+',help='first run is the paired baseline')
    p.add_argument('--groups',nargs='+',choices=('WX_Heavy','M4','M6'),default=['WX_Heavy'])
    a = p.parse_args()
    if not all(x.isidentifier() for x in [a.name,*a.runs]):
        p.error('use local experiment names')
    rows = [r for g in a.groups for r in compare([ROOT/name for name in a.runs],g)]
    folder = ROOT/a.name
    folder.mkdir(exist_ok=False)
    table(folder/'delta.csv',rows)
    for r in rows:
        if r['actor']=='all':
            print(r['group'],r['run'],r['correct'],'correct',r['wrong'],'wrong',
                  r['missed'],'missed',r['abstained'],'abstained',r['unexplained'],'unexplained')


if __name__=='__main__':
    main()
