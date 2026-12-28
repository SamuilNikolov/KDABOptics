"""Reconcile the per-view release rules with the independent weather comparison."""
import csv
from pathlib import Path

from .check_weather_grid import SKIES,PROFILES,ROOT

NAMES=('either','a','b','both','repeat','other_view','separated5','separated10','changed')
TYPES=('C172P','DA42','DA62','A320neo','B739')


def check(root=ROOT):
    data={}
    with (root/'view_votes.csv').open(newline='') as f:
        for row in csv.DictReader(f,strict=True):
            key=tuple(row.pop(col) for col in ('schedule','profile','rule','grouping','value'))
            if key in data:
                raise ValueError('duplicate rule summary')
            data[key]={k:int(v) for k,v in row.items()}
    if len(data)!=576:
        raise ValueError('incomplete data')
    with (root/'weather_grid_scores.csv').open(newline='') as f:
        scores={(r['profile'],r['weather']):r for r in csv.DictReader(f) if r['grouping']=='all'}
    sums=('recordings','samples','supported','no_position','abstained','correct','wrong',
          'swaps','other_errors','both_voted','disagreements')
    for schedule,n in [('primary',12),('all',131)]:
        for model in PROFILES:
            for rule in NAMES:
                def item(group='all',value='all'):
                    return data[schedule,model,rule,group,value]
                total=item()
                for tag,values in [('weather',SKIES),('type',TYPES),('diamonds',SKIES)]:
                    members=[item(tag,x) for x in values]
                    expected=[item('type','DA42'),item('type','DA62')] if tag=='diamonds' else [total]
                    if any(sum(r[k] for r in members)!=sum(r[k] for r in expected) for k in sums):
                        raise ValueError('inconsistent subset')
                if (total['recordings'],total['passages'])!=(55,9):
                    raise ValueError('wrong cohort')
                for sky in SKIES:
                    w=item('weather',sky)
                    if schedule=='primary' and rule=='either':
                        ref=scores[model,sky]
                        if ((w['correct'],w['wrong']+w['correct'],w['swaps'],w['supported'])!=
                            tuple(int(ref[k]) for k in ('correct','issued','diamond_swaps','positions'))):
                            raise ValueError('baseline disagreement')
    for (schedule,model,rule,tag,key),r in data.items():
        def get(m):
            return data[schedule,model,m,tag,key]
        def count(m):
            return get(m)['correct']+get(m)['wrong']
        both=r['both_voted']
        if not (min(r.values())>=0 and r['samples']==r['recordings']*(12 if schedule=='primary' else 131)
                and r['supported']+r['no_position']==r['samples']
                and r['abstained']+count(rule)==r['supported']
                and r['wrong']==r['swaps']+r['other_errors']
                and r['swap_passages']<=r['affected_passages']<=r['passages']
                and r['affected_passages']<=r['wrong'] and r['swap_passages']<=r['swaps']
                and count('both')==both-r['disagreements']
                and count('either')==count('a')+count('b')-both-r['disagreements']
                and all(r[k]==get('either')[k] for k in
                        ('supported','both_voted','disagreements','recordings','passages'))):
            raise ValueError('invalid rule counts')
        for col in ('correct','wrong','swaps'):
            if not get('separated10')[col]<=get('separated5')[col]<=get('other_view')[col]<=get('either')[col]:
                raise ValueError('nested release mismatch')
    return len(data)


if __name__=='__main__':
    print('Verified',check(),'optical voting groups')
