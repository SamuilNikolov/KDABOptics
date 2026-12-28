"""Verify the published association tables without local media or dependencies."""
import csv
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/'docs'/'metrics'
LIVE={('roll42','high-noon'):2,('roll42','cold-front'):2,('roll42','backlight'):4,
      ('trainer','sunset'):12}
PROJECTION={('projection',k):3 for k in
            ('parallel','separated','crossing','swap','restart','drop','lowcross')}
SHIFTS=(0,-400,-300,-200,-160,-120,-80,-40,40,60,80,100,120,160,200,300,400)
AGES=('fresh','jitter','hidden','bounded')
METHODS=('locked','nearest','radius','motion','continuity')
FIELDS=('takes trials opened opening_error linked changed wrong wrong_same scored '
        'scored_wrong alerts_wrong clears_wrong ahead_clean behind_clean clear_clean '
        'unresolved_clean conflict precise').split()


def read(path,scenes,reference=None,method='bridge'):
    methods=METHODS if reference is None else (method,)
    rows={}
    with path.open(newline='') as src:
        data=csv.reader(src)
        if next(data)!=['scene','condition','age','method','shift_m',*FIELDS]:
            raise ValueError('column mismatch')
        for scene,sky,age,method,shift,*counts in data:
            key=scene,sky,age,method,int(shift)
            if key in rows:
                raise ValueError('duplicate row')
            c=dict(zip(FIELDS,map(int,counts),strict=True))
            rows[key]=c
            clean=c['scored']-c['scored_wrong']
            if not (min(c.values())>=0 and c['takes']==scenes[scene,sky]
                    and c['trials']==c['takes']*256
                    and c['opening_error']<=c['opened']<=c['trials']
                    and c['wrong_same']<=c['wrong']<=c['linked']<=c['opened']
                    and c['wrong']-c['wrong_same']<=c['changed']<=c['linked']-c['wrong_same']
                    and c['alerts_wrong']+c['clears_wrong']<=c['scored_wrong']<=c['wrong']
                    and c['precise']<=clean<=c['linked']-c['wrong']
                    and c['conflict']==0
                    and sum(c[k] for k in FIELDS if k.endswith('_clean'))==clean):
                raise ValueError(f'inconsistent counts at {key}')
    expected={(s,k,a,m,d) for s,k in scenes for a in AGES for m in methods for d in SHIFTS}
    if set(rows)!=expected:
        raise ValueError('incomplete grid')
    for (s,k,a,m,d),row in rows.items():
        baseline=rows[s,k,a,'locked',0] if reference is None else reference[s,k,a,'locked',0]
        if any(row[f]!=baseline[f] for f in ('opened','opening_error')):
            raise ValueError('late shift changed initial lock')
        if m in ('locked','continuity') and row['changed']:
            raise ValueError('unexpected change in local ID')
        if m in ('locked','bridge','short') and any(row[f]!=rows[s,k,a,m,0][f]
                                           for f in FIELDS[:10]+['precise']):
            raise ValueError('position affected frozen attribution')
        if a=='bounded' and any(row[f]!=rows[s,k,'hidden',m,d][f] for f in FIELDS[:10]):
            raise ValueError('age policy affected assignment')
    return rows


if __name__=='__main__':
    a=read(ROOT/'live_association.csv',LIVE)
    b=read(ROOT/'projected_association.csv',PROJECTION)
    c=read(ROOT/'live_bridge.csv',LIVE,a)
    d=read(ROOT/'projected_bridge.csv',PROJECTION,b)
    e=read(ROOT/'live_short.csv',LIVE,a,'short')
    f=read(ROOT/'projected_short.csv',PROJECTION,b,'short')
    print('Verified',len(a)+len(c)+len(e),'image rows and',len(b)+len(d)+len(f),'point rows')
