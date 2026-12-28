"""Validate public matched-model summaries without a database, footage or weights."""
from itertools import product

from .check_resection import read

ARMS=('bundled','guarded')
SKY=('backlight','cold-front','high-noon','sunset','three-decks')
TYPES=('A320neo','B739','DA42','DA62','C172P')
RUNS={'backlight':7,'cold-front':8,'high-noon':8,'sunset':3,'three-decks':3,'all':29}
SCENES=(('none','0'),('step','-40'),('step','40'),
        ('full','-120'),('full','-40'),('full','40'),('full','120'))
METHODS=('change','unlinked','camera','paired','sustained','padded','withhold')


def sums(table,parts,skip):
    for k,n in table.items():
        if k not in skip and n!=sum(r[k] for r in parts):
            raise ValueError('inconsistent marginal '+k)


def check():
    states=read('model_pair_states',['schedule','grouping','value'])
    types=read('model_pair_confusion',['profile','reference','prediction'])
    costs=read('model_pair_costs',['profile','grouping','value'])
    trials=read('model_pair_decisions',['weather','method','onset','shift_m'])
    size=len(states)+len(types)+len(costs)+len(trials)
    for schedule,n in [('integer',12),('grid',131)]:
        all_states=states[schedule,'all','all']
        for group,values in [('weather',SKY),('aircraft',TYPES)]:
            skip={k for k in all_states if k.endswith(('_mae','_p95'))}|{'paths'}
            sums(all_states,[states[schedule,group,v] for v in values],skip)
        for group,value in [('all','all')]+[('weather',v) for v in SKY]+[('aircraft',v) for v in TYPES]:
            row=states[schedule,group,value]
            if not (row['scheduled']==row['takes']*n and row['paths']<=row['takes']
                    and row['shared_calls']==sum(row[k] for k in ('both_correct','both_wrong','improved','lost'))
                    and row['neither_position']==row['scheduled']+row['shared']-row['bundled_ok']-row['guarded_ok']):
                raise ValueError('bad position or recognition groups')
            if group!='aircraft' and row['takes']!=RUNS[value]:
                raise ValueError('missing configuration')
            if any(sum(row[a+'_closer_'+k] for a in ARMS)>row['shared']
                   for k in ('station','height','speed')):
                raise ValueError('too many model comparisons')
            for a in ARMS:
                if not (row[a+'_ok']+row[a+'_missing']+row[a+'_unsupported']==row['scheduled']
                        and row['shared']<=row[a+'_ok'] and row['shared_calls']<=row[a+'_shared_voted']):
                    raise ValueError('inconsistent support')
                for mask,limit in [('own',row[a+'_ok']),('shared',row['shared'])]:
                    p=a+'_'+mask+'_'
                    if not (row[p+'correct']<=row[p+'voted']<=limit and row[p+'outside20']<=limit):
                        raise ValueError('bad abstention counts')
                    for k,v in row.items():
                        if k.startswith(p) and k.endswith(('_mae','_p95')) and (v is None)!=(limit==0):
                            raise ValueError('empty metric group')
    for arm,actual in product(ARMS,TYPES):
        row=states['integer','aircraft',actual]
        cells={k[2]:v['epochs'] for k,v in types.items() if k[:2]==(arm,actual)}
        if not (sum(cells.values())==row['scheduled']
                and cells[actual]==row[arm+'_own_correct']
                and cells['missing']==row[arm+'_missing']
                and cells['unsupported']==row[arm+'_unsupported']
                and cells['abstained']==row[arm+'_ok']-row[arm+'_own_voted']):
            raise ValueError('confusion matrix mismatch')
    for arm in ARMS:
        all_times=costs[arm,'all','all']
        for group,values in [('weather',SKY),('run_order',('1','2'))]:
            sums(all_times,[costs[arm,group,v] for v in values],
                 {'service_hz','service_ms_p50','service_ms_p95','fifo_ms_p95','service_max_ms','fifo_max_ms'})
    for (arm,group,v),row in costs.items():
        if not (row['rectified']<=row['frames']<=480*row['takes'] and row['late100']<=row['frames']
                and 0<row['service_ms_p50']<=row['service_ms_p95']<=row['fifo_ms_p95']
                and row['service_ms_p95']<=row['service_max_ms']<=row['fifo_max_ms']
                and row['fifo_ms_p95']<=row['fifo_max_ms'] and row['late_takes']<=min(row['late100'],row['takes'])
                and row['service_hz']>0):
            raise ValueError('invalid cost row')
        if group!='run_order' and any(costs['guarded',group,v][c]!=row[c] for c in ('takes','frames','rectified')):
            raise ValueError('different input availability')
    for method,(onset,shift) in product(METHODS,SCENES):
        sums(trials['all',method,onset,shift],[trials[v,method,onset,shift] for v in SKY],set())
        target='inside' if shift=='0' else 'ahead' if int(shift)>0 else 'behind'
        for sky,n in RUNS.items():
            r=trials[sky,method,onset,shift]
            if (r['scheduled']!=n*256
                    or r['shared']!=sum(r[k] for k in ('both_target','improved','lost','neither_target'))
                    or r['shared']<r['bundled_ok']+r['guarded_ok']-r['scheduled']):
                raise ValueError('unmatched evidence')
            for arm,positive in zip(ARMS,('lost','improved')):
                counts=sum(r[arm+'_'+k] for k in ('inside','ahead','behind','unresolved'))
                missing=sum(r[arm+'_'+k] for k in ('missing','unsupported','conflict'))
                selected=r[arm+'_target']
                if not (r['shared']<=counts==r[arm+'_ok'] and counts+missing==r['scheduled']
                        and selected==r[arm+'_'+target]
                        and 0<=selected-r['both_target']-r[positive]<=counts-r['shared']):
                    raise ValueError('invalid target count')
    if (len(states),len(costs),len(trials))!=(22,16,294):
        raise ValueError('unexpected groups')
    return size


if __name__=='__main__':
    print(f'checked {check()} paired-model aggregate rows')
