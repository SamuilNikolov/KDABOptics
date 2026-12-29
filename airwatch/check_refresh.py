"""Validate public stereo replacement, scale and type results without private images."""
import csv
from math import isfinite
from pathlib import Path

from .refresh_summary import MODES,SKIES,RULES

ROOT=Path(__file__).resolve().parents[1]/'docs'/'metrics'


def read(root,table,keys):
    result={}
    with (root/(table+'.csv')).open(newline='') as f:
        for row in csv.DictReader(f,strict=True):
            k=tuple(row.pop(x) for x in keys.split())
            row.pop('reference',None)
            if k in result or None in row or None in row.values():
                raise ValueError('duplicate or malformed metric')
            values={x:None if not y else float(y) for x,y in row.items()}
            if any(v is not None and (not isfinite(v) or v<0.) for v in values.values()):
                raise ValueError('invalid value')
            result[k]=values
    return result


def verify(root=ROOT):
    poses=read(root,'refresh_positions','sky mode policy')
    radio=read(root,'refresh_radio','sky mode policy')
    polls=read(root,'refresh_windows','mode end_slot')
    fits=read(root,'refresh_scale','sky phase')
    votes=read(root,'scale_votes','group mode rule')
    tables=(poses,radio,polls,fits,votes)
    if list(map(len,tables))!=[60,60,85,24,90]:
        raise ValueError('wrong design')
    for m in MODES:
        for policy in RULES:
            for sky in ('all',*SKIES):
                n=15 if sky=='all' else 5
                for data,count in ((poses,131),(radio,256)):
                    r=data[sky,m,policy]
                    ref=data[sky,'reported' if policy=='locked' else m,'locked']
                    if not (r['scheduled']==n*count==r['available']+r['missing']+r.get('unsupported',0)
                            and r['paired']==ref['available']-r['lost']==r['available']-r['gained']):
                        raise ValueError('inconsistent support')
                    for k,v in r.items():
                        if 'mae_' in k or k.startswith('p95'):
                            size='paired' if k.startswith(('ref','paired')) else 'available'
                            if (v is None)!=(r[size]==0):
                                raise ValueError('invalid denominator')
                        elif sky=='all' and v!=sum(data[s,m,policy][k] for s in SKIES):
                            raise ValueError('inconsistent weather count')
                o,b=poses[sky,m,policy],radio[sky,m,policy]
                if not (o['gained_far']<=min(o['far'],o['gained']) and
                        b['false']+b['unresolved']<=b['available'] and
                        b['minus25']<=b['minus40']<=b['available'] and
                        b['plus25']<=b['plus40']<=b['available']):
                    raise ValueError('inconsistent optical or 1 Hz count')
        for s in range(195,436,15):
            v=polls[m,str(s)]
            if not (v['locked_matches']<=v['possible_matches']<=v['both_detected']<=v['available_pairs']
                    <=v['planned']==60*v['designated'] and v['new_fit']<=v['new_b']<=v['designated']):
                raise ValueError('invalid opportunity count')
        for rule in ('raw','upper','strict','agree','a','b'):
            all_rows=votes['all',m,rule]
            for key in ('all','sunset_crossing','remaining'):
                group=votes[key,m,rule]
                if not (group['correct']+group['wrong']+group['withheld']==group['supported']
                        <=group['scheduled'] and group['longest_wrong']<=group['wrong'] and
                        group['paired']<=group['supported']):
                    raise ValueError('inconsistent releases')
            for k in ('scheduled','supported','correct','wrong','withheld','paired'):
                if all_rows[k]!=sum(votes[g,m,rule][k] for g in ('sunset_crossing','remaining')):
                    raise ValueError('challenge mismatch')
            if all_rows['supported']!=poses['all',m,'locked']['available']:
                raise ValueError('changed vote population')
    for sky in ('all',*SKIES):
        for k in ('scheduled','no_image','estimated','ready','over_30hz'):
            if fits[sky,'all'][k]!=sum(fits[sky,p][k] for p in ('before','increase','hold','decrease','after')):
                raise ValueError('bad scale phase totals')
        r=fits[sky,'all']
        if not r['over_30hz']<=r['ready']<=r['estimated']<=r['scheduled']-r['no_image']:
            raise ValueError('bad fit counters')
    return sum(map(len,tables))


if __name__=='__main__':
    print('Checked',verify(),'aggregate rows')
