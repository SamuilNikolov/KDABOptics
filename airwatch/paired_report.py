"""Cross-check a completed paired audit against its independent ledgers before reporting."""
import argparse
from collections import Counter,defaultdict
import csv
from math import isfinite

from .recordings import read,MODELS
from .reserve_audit import ARMS,EXTRA,checked_records
from .reserve_protocol import DEST,bind,identifier,digest
from .weather_data import ROOT


STATES = {'miss':'missed','abstain':'abstained','correct':'correct','wrong':'wrong'}
COUNTS = ('projected','paired','found',*STATES.values())
TIME_COUNTS = ('frames','over_budget',*EXTRA)
ROLES = ('target','secondary')


def keyed(rows,*columns):
    result = {tuple(r[k] for k in columns):r for r in rows}
    if len(result)!=len(rows):
        raise ValueError('duplicate ledger keys')
    return result


def check_metrics(rows):
    pairs = keyed(rows,'group','role','scope','arm')
    for (group,role,scope,arm),row in pairs.items():
        n = int(row['projected'])
        if (role not in ROLES or arm not in ARMS or n<=0 or min(int(row[k]) for k in COUNTS)<0
                or int(row['found'])+int(row['missed'])!=n or int(row['paired'])>int(row['found'])
                or sum(int(row[k]) for k in STATES.values())!=n):
            raise ValueError('invalid exposure counts')
        other = pairs.get((group,role,scope,ARMS[1-ARMS.index(arm)]))
        if other is None or any(row[k]!=other[k] for k in ('projected','paired')):
            raise ValueError('unmatched projections')
        for k in ('paired','found'):
            lo,hi = (row[k+'_deg'+q] for q in ('50','95'))
            if int(row[k]):
                if not 0<=float(lo)<=float(hi)<=180:
                    raise ValueError('invalid angle percentiles')
            elif lo not in ('',None) or hi not in ('',None):
                raise ValueError('angle without a detection')
    return pairs


def reconcile(tables,clips):
    pooled = check_metrics(tables['group'])
    groups = set(clips.values())
    roles = {(g,r) for g,r,_,_ in pooled}
    if (not groups or any((g,'target') not in roles for g in groups)
            or any(g not in groups or s!='all' for g,_,s,_ in pooled)):
        raise ValueError('wrong evaluation groups')
    for level in ('clip','aircraft'):
        sums = defaultdict(Counter)
        for (g,r,s,a),v in check_metrics(tables[level]).items():
            if (level=='clip' and clips.get(s)!=g) or (level=='aircraft' and s not in MODELS):
                raise ValueError('unexpected evaluation scope')
            sums[g,r,'all',a].update({k:int(v[k]) for k in COUNTS})
        if set(sums)!=set(pooled) or any(sums[key][k]!=int(row[k])
                for key,row in pooled.items() for k in COUNTS):
            raise ValueError('inconsistent '+level+' ledger')

    clocks = keyed(tables['timing'],'group','scope','arm')
    expected = {(g,s,a) for s,g in clips.items() for a in ARMS}|{(g,'all',a) for g in groups for a in ARMS}
    if set(clocks)!=expected:
        raise ValueError('unexpected timing keys')
    for (g,s,a),v in clocks.items():
        if (not 0<=float(v['ms50'])<=float(v['ms95']) or not isfinite(float(v['ms95']))
                or min(int(v[k]) for k in TIME_COUNTS)<0 or not 0<=int(v['over_budget'])<=int(v['frames'])
                or int(v['frames'])<=0 or v['frames']!=clocks[g,s,ARMS[0]]['frames']):
            raise ValueError('invalid clock')
        if s=='all' and any(int(v[k])!=sum(int(clocks[g,c,a][k]) for c in clips if clips[c]==g)
                            for k in TIME_COUNTS):
            raise ValueError('inconsistent pooled timings')

    transitions = keyed(tables['transitions'],'group','role',*ARMS)
    for (g,r,left,right),v in transitions.items():
        if (g,r) not in roles or left not in STATES or right not in STATES or int(v['count'])<=0:
            raise ValueError('unexpected transition')
    confusion = Counter()
    mistakes = Counter()
    for key,v in keyed(tables.get('confusion',[]),'group','arm','role','reference','predicted').items():
        g,a,r,truth,label = key
        n = int(v['count'])
        if (g,r) not in roles or a not in ARMS or truth not in MODELS or label not in MODELS or n<=0:
            raise ValueError('invalid type counts')
        confusion[g,r,a,truth==label]+=n
        if truth!=label:
            mistakes[key]+=n
    extras = Counter()
    for (clip,arm,frame,track),v in keyed(tables.get('errors',[]),'clip','arm','frame','track').items():
        g,r = v['group'],v['role']
        if clips.get(clip)!=g or arm not in ARMS or int(frame)<0 or v['predicted'] not in MODELS:
            raise ValueError('invalid error entry')
        if r in ROLES:
            mistakes[g,arm,r,v['reference'],v['predicted']]-=1
        elif r+'_calls' in EXTRA and not v['reference']:
            extras[g,clip,arm,r+'_calls']+=1
        else:
            raise ValueError('invalid error role')
    if any(mistakes.values()) or any(extras[g,s,a,k]!=int(v[k])
            for (g,s,a),v in clocks.items() if s!='all' for k in EXTRA if k.endswith('_calls')):
        raise ValueError('inconsistent error ledger')
    for (g,r,_,a),v in pooled.items():
        for state,metric in STATES.items():
            if int(v[metric])!=sum(int(t['count']) for t in transitions.values()
                                   if (t['group'],t['role'],t[a])==(g,r,state)):
                raise ValueError('inconsistent transitions')
        if int(v['correct'])!=confusion[g,r,a,True] or int(v['wrong'])!=confusion[g,r,a,False]:
            raise ValueError('inconsistent confusion totals')
    for g,r in sorted(roles):
        sub = [v for v in transitions.values() if (v['group'],v['role'])==(g,r)]
        gains = sum(int(v['count']) for v in sub if v['baseline']!='correct' and v['analyzer']=='correct')
        losses = sum(int(v['count']) for v in sub if v['baseline']=='correct' and v['analyzer']!='correct')
        yield dict(group=g,role=r,gained=gains,lost=losses,net=gains-losses)


def report(folder,plan,index):
    prior = folder/'audit'
    receipt = read(prior/'receipt.json')
    actual = {p.name:digest(p) for p in prior.glob('*.csv')}
    if (identifier(plan)!=receipt['protocol'] or identifier(index)!=receipt['inputs']
            or receipt['results']!=actual or identifier(plan)!=index['protocol']):
        raise ValueError('changed audit or input receipt')
    checked_records(folder,index)
    tables = {}
    for filename in actual:
        with (prior/filename).open(encoding='utf8') as f:
            tables[filename[:-4]] = list(csv.DictReader(f))
    return list(reconcile(tables,{c:v['group'] for c,v in index['clips'].items()}))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    selection = p.add_mutually_exclusive_group(required=True)
    selection.add_argument('--development')
    selection.add_argument('--token')
    a = p.parse_args()
    if a.development:
        from .development_pair import bind as development
        if not a.development.isidentifier():
            p.error('use a local development name')
        folder = ROOT/a.development
        plan,index = development(folder)
    else:
        folder = DEST
        if not (folder/'audit'/'receipt.json').is_file():
            p.error('run the frozen audit first')
        plan,index = bind(a.token)
    for row in report(folder,plan,index):
        print(row)
