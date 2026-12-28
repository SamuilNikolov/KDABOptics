"""Reconcile the three camera treatments with weather, pilot and voting releases."""
import csv
from math import isfinite

from .camera_effects import PAIRS
from .check_weather_grid import SKIES,CONFIGS,ROOT,check_mean
from .check_view_votes import TYPES
from .control_report import MODES

KEYS=('schedule','grouping','value')


def load(path,columns):
    out={}
    with path.open(newline='') as f:
        for item in csv.DictReader(f,strict=True):
            key=tuple(item.pop(col) for col in columns)
            if key in out or None in item or None in item.values():
                raise ValueError('duplicate or malformed record')
            row={}
            for k,v in item.items():
                n=(float(v) if v else None) if '_mae_' in k else int(v)
                if n is not None and (n<0 or not isfinite(n)):
                    raise ValueError('invalid score')
                row[k]=n
            out[key]=row
    return out


def difference(r,name):
    return r[name+'_gained']-r[name+'_lost']


def compare(r,a,b):
    if not (r['scheduled']==a['scheduled']==b['scheduled'] and r['draws']==a['draws']==b['draws']
            and r['both']+r['position_lost']==a['positions']
            and r['both']+r['position_gained']==b['positions']
            and a['common']==b['common']<=r['both']
            and r['both']+r['position_lost']+r['position_gained']<=r['scheduled']
            and max(r[k] for k in ('a_vote_changed','b_vote_changed','vote_changed'))<=r['both']
            and r['swap_to_silent']+r['swap_to_right']+r['swap_to_other']<=r['swap_lost']
            and r['swap_lost']+r['swap_to_swap']<=a['own_vote_wrong']
            and r['swap_gained']+r['swap_to_swap']<=b['own_vote_wrong']):
        raise ValueError('inconsistent optical pair')
    if (difference(r,'right')!=b['own_vote_correct']-a['own_vote_correct'] or
            difference(r,'swap')+difference(r,'other')!=b['own_vote_wrong']-a['own_vote_wrong'] or
            sum(difference(r,k) for k in ('right','silent','swap','other'))!=difference(r,'position')):
        raise ValueError('unbalanced optical transitions')
    for k in ('usable','minus40','plus40','false_direction'):
        if (difference(r,k)!=b[k]-a[k] or r[k+'_lost']>a[k] or r[k+'_gained']>b[k]
                or a[k]+r[k+'_gained']>a['draws']):
            raise ValueError('unbalanced report transitions')


def check(root=ROOT):
    data=load(root/'camera_controls.csv',KEYS+('mode',))
    changes=load(root/'camera_effects.csv',KEYS+('before','after'))
    pilot=load(root/'camera_pilot.csv',KEYS+('mode',))
    if (len(data),len(changes),len(pilot))!=(132,102,36):
        raise ValueError('incomplete camera comparison')
    with (root/'weather_grid_scores.csv').open(newline='') as f:
        prior={r['weather']:r for r in csv.DictReader(f) if r['profile']=='guarded' and r['grouping']=='all'}
    with (root/'view_votes.csv').open(newline='') as f:
        votes={(r['schedule'],r['rule'],r['value']):r for r in csv.DictReader(f)
               if r['profile']=='guarded' and r['grouping']=='weather'}
    for (schedule,cat,value,mode),r in data.items():
        if not (r['scheduled']==r['positions']+r['unsupported']+r['missing']
                ==r['recordings']*{'primary':12,'all':131}[schedule] and r['common']<=r['positions']
                and r['draws']==256*r['recordings'] and 0<r['frames']<=480*r['recordings']
                and r['frames']==data[schedule,cat,value,'registered']['frames']
                and r['frames']>=r['b_available'] and r['a_changed']==0
                and max(r['minus40'],r['plus40'],r['false_direction'])<=r['usable']<=r['draws']):
            raise ValueError('unexpected availability or first camera drift')
        for name,w in [('own','positions'),('matched','common')]:
            for key in ('a_vote','b_vote','vote'):
                if r[name+'_'+key+'_wrong']+r[name+'_'+key+'_correct']>r[w]:
                    raise ValueError('impossible label count')
        if mode=='registered' and cat=='sky':
            for rule,key in [('a','a_vote'),('b','b_vote'),('either','vote')]:
                ref=votes[schedule,rule,value]
                if (r['positions'],r['own_'+key+'_correct'],r['own_'+key+'_wrong'])!=tuple(
                        int(ref[col]) for col in ('supported','correct','wrong')):
                    raise ValueError('original vote mismatch')
            if any(int(prior[value][k])!=r[k] for k in ('draws','usable','false_direction','minus40','plus40')):
                raise ValueError('original 1 Hz decisions changed')
    for sched in ('primary','all'):
        for mode in MODES:
            total=data[sched,'all','all',mode]
            if total['recordings']!=55 or total['frames']!=26247:
                raise ValueError('missing cameras')
            for cat,keys in [('sky',SKIES),('aircraft',TYPES),('config',CONFIGS)]:
                parts=[data[sched,cat,k,mode] for k in keys]
                if any(sum(r[k] for r in parts)!=total[k] for k in total if '_mae_' not in k):
                    raise ValueError('group total mismatch')
                for name,w in [('own','positions'),('matched','common')]:
                    check_mean(total,parts,w,[k for k in total if k.startswith(name+'_mae_')])
        for a,b in PAIRS:
            total=changes[sched,'all','all',a,b]
            for cat,keys in [('all',['all']),('sky',SKIES),('aircraft',TYPES)]:
                parts=[]
                for key in keys:
                    r=changes[sched,cat,key,a,b]
                    compare(r,data[sched,cat,key,a],data[sched,cat,key,b])
                    parts.append(r)
                if any(sum(row[k] for row in parts)!=v for k,v in total.items()):
                    raise ValueError('pair total mismatch')
            twins=[changes[sched,'aircraft',v,a,b] for v in ('DA42','DA62')]
            skies=[changes[sched,'diamonds',sky,a,b] for sky in SKIES]
            if any(sum(x[k] for x in twins)!=sum(y[k] for y in skies) for k in total):
                raise ValueError('twin subset mismatch')
            r=changes[sched,'pilot','backlight',a,b]
            compare(r,pilot[sched,'all','all',a],pilot[sched,'all','all',b])
    return len(data)+len(changes)


if __name__=='__main__':
    print('Verified',check(),'camera summaries')
