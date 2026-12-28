"""Check published moving replay counts, paired controls and partitions offline."""
from itertools import product

if __package__:
    from .check_resection import read
else:
    from check_resection import read


SKIES=('backlight','cold-front','high-noon','sunset','three-decks')
PATHS=tuple('path_'+s for s in ('arrival','climb','crossing','departure','elevated',
                                'jet739','raised','roll42','trainer','twin42','twin62'))
RULES=('archive','processed','fifo100')
AGES=('fresh','jitter','hidden','bounded')
SHIFTS=('-120','-40','0','40','120')


def check_grid(table,suffixes,counts):
    """Both path and weather partitions must account for every observation."""
    groups=('all',*SKIES,*PATHS)
    if set(table)!={(g,*s) for g,s in product(groups,suffixes)}:
        raise ValueError('incomplete or unexpected table keys')
    for row in table.values():
        if any(row[k] is None or not row[k].is_integer() for k in counts):
            raise ValueError('invalid count')
    for s,partition in product(suffixes,(SKIES,PATHS)):
        for name in counts:
            if table['all',*s][name]!=sum(table[g,*s][name] for g in partition):
                raise ValueError(f'inconsistent total for {name}')


def check():
    eye=read('moving_optics',['group','delivery'])
    radio=read('moving_radio',['group','delivery','age','shift_m'])
    speed=read('moving_speed',['group'])
    check_grid(speed,[()],('takes','pairs','rectified','late100'))
    check_grid(eye,list(product(RULES)),('takes','epochs','missing','unsupported','supported',
                'outside20','voted','correct','lost','gained','shared','new_outside20','recovered20'))
    outcomes=('ahead','behind','inside','unresolved','conflict')
    check_grid(radio,list(product(RULES,AGES,SHIFTS)),('trials','missing','unsupported','supported',
               'unsupported_alert','precise',*outcomes))
    if speed['all',]['takes']!=29 or eye['all','archive']['supported']!=268:
        raise ValueError('changed source recordings')
    for (g,),s in speed.items():
        if not (0<s['takes']<=s['pairs']<=480*s['takes'] and s['rectified']<=s['pairs']
                and s['late100']<=s['pairs'] and s['service_hz']>0.):
            raise ValueError('invalid runtime totals')
        for key in ('registration','a','b','pairing','service','fifo'):
            if s[key+'_ms_p50']>s[key+'_ms_p95']:
                raise ValueError('invalid runtime percentiles')
        if s['service_ms_p95']>s['fifo_ms_p95']:
            raise ValueError('negative queue delay')
    for (g,rule),r in eye.items():
        ref=eye[g,'archive']
        n=r['supported']
        if not (speed[g,]['takes']==r['takes'] and r['epochs']==12*r['takes']
                and r['missing']+r['unsupported']+n==r['epochs']
                and r['correct']<=r['voted']<=n and r['outside20']<=n
                and r['shared']+r['gained']==n and r['shared']+r['lost']==ref['supported']
                and r['new_outside20']<=r['outside20'] and r['recovered20']<=ref['outside20']
                and r['new_outside20']+r['recovered20']<=r['shared']):
            raise ValueError('invalid matched optical counts')
        if rule=='archive' and any(r[k] for k in ('gained','lost','new_outside20','recovered20')):
            raise ValueError('baseline changed against itself')
        for metric in ('along_m','horizontal_m','up_m','along_mps','speed_mps'):
            low,high=r[metric+'_p50'],r[metric+'_p90']
            if (n and not (None not in (low,high) and low<=high)) or (not n and (low,high)!=(None,None)):
                raise ValueError('invalid optical percentiles')
        baseline=radio[g,rule,'fresh','0']
        for age in AGES:
            prior=None
            for shift in SHIFTS:
                result=radio[g,rule,age,shift]
                if (result['trials']!=256*r['takes']
                        or any(result[k]!=baseline[k] for k in ('missing','unsupported','supported'))
                        or result['precise']!=radio[g,rule,age,'0']['precise']
                        or result['trials']!=sum(result[k] for k in ('missing','unsupported','supported'))
                        or result['unsupported_alert']>result['unsupported']
                        or result['precise']>result['supported']
                        or sum(result[k] for k in outcomes)!=result['supported']):
                    raise ValueError('invalid radio accounting')
                if prior and (result['ahead']<prior['ahead'] or result['behind']>prior['behind']):
                    raise ValueError('non-monotone displacement counts')
                if age=='bounded':
                    hidden=radio[g,rule,'hidden',shift]
                    if any(result[k]>hidden[k] for k in ('ahead','behind','inside','precise')):
                        raise ValueError('wider age made a new decision')
                prior=result
    return len(eye)+len(radio)+len(speed)


if __name__=='__main__':
    print(f'checked {check()} moving-camera aggregate rows')
