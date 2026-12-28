"""Reconcile published survey decisions against timing and calibration controls."""
from itertools import product

if __package__:
    from .check_resection import read
else:
    from check_resection import read


def check():
    keys=['capture','case','policy']
    motion=read('survey_optics',keys)
    radio=read('survey_radio',keys+['shift_m'])
    pairs=read('survey_transitions',['capture','case','shift_m','before'])
    nominal=read('pose_optics',['capture','error','amount','onset_s'])
    grid=read('pose_limits',['capture','factor','hypotheses','shift_m'])
    cases=('nominal','mixed','drift','principal','subpixel','mislabeled','shared')
    policies=('reported','neighborhood','resection','verified')
    changes=('-120','-40','0','40','120')
    size=len(motion)+len(radio)+len(pairs)
    for mode,takes in [('simultaneous',20),('registered',29)]:
        outcomes=('ahead','behind','inside','unresolved','unavailable')
        def count(row,label):
            if label=='unavailable':
                return row['missing']+row['unsupported']+row['conflict']
            return row[label]
        for case,shift in product(cases,('-40','0','40')):
            before=radio[mode,case,'reported',shift]
            after=radio[mode,case,'verified',shift]
            matrix={k:pairs.pop((mode,case,shift,k)) for k in outcomes}
            for k in outcomes:
                if (set(matrix[k])!=set(outcomes) or sum(matrix[k].values())!=count(before,k)
                        or sum(r[k] for r in matrix.values())!=count(after,k)):
                    raise ValueError('matched transitions do not reproduce margins')
        for case,policy in product(cases,policies):
            key=mode,case,policy
            if policy!='neighborhood':
                o=motion[key]
                if not (o['takes']==takes and o['epochs']==takes*12
                        and o['epochs']==o['supported']+o['unsupported']+o['missing']
                        and o['outside20']<=o['supported'] and o['correct']<=o['voted']<=o['supported']
                        and o['shared']+o['lost']==motion[mode,'nominal','reported']['supported']
                        and o['shared']+o['gained']==o['supported']):
                    raise ValueError('invalid optical counts')
                for when in ('early','late'):
                    if sum(o[when+'_'+k] for k in ('keep','update','withhold'))!=takes:
                        raise ValueError('missing control check')
                if case=='nominal' and policy=='reported':
                    b=nominal[mode,'nominal','0.0','0']
                    if any(o[k]!=b[k] for k in set(o)&set(b)):
                        raise ValueError('motion baseline changed')
            previous=None
            for shift in changes:
                r=radio[*key,shift]
                ok=r['supported']
                if not (r['takes']==takes and r['trials']==takes*256==ok+r['missing']+r['unsupported']
                        and ok==sum(r[k] for k in ('ahead','behind','inside','unresolved','conflict'))
                        and r['alerts_on_nominal_clear']<=r['shared']<=ok
                        and r['takes_inside']<=r['takes_supported']<=takes
                        and r['takes_alerted']<=r['takes_supported'] and ok<=256*r['takes_supported']):
                    raise ValueError('inconsistent comparison counts')
                if previous and (previous['supported']!=ok or previous['behind']<r['behind']
                                 or previous['ahead']>r['ahead']):
                    raise ValueError('incorrect shifted comparison')
                previous=r
                if policy=='neighborhood':
                    b=radio[mode,case,'reported',shift]
                    if any(r[k]>b[k] for k in ('ahead','behind','inside','supported')):
                        raise ValueError('neighborhood added a decision')
                if policy in ('neighborhood','reported'):
                    if case=='nominal':
                        factor,num=('0.1','11') if policy=='neighborhood' else ('0.0','1')
                        if r!=grid[mode,factor,num,shift]:
                            raise ValueError('control changed')
                    if case in ('subpixel','mislabeled','shared') and r!=radio[mode,'drift',policy,shift]:
                        raise ValueError('unused landmarks affected controls')
                if policy=='resection' and case=='shared' and r!=radio[mode,'mislabeled',policy,shift]:
                    raise ValueError('independent checks leaked into proposal')
    if pairs or (len(motion),len(radio))!=(42,280):
        raise ValueError('unexpected scenario')
    return size


if __name__=='__main__':
    print(f'checked {check()} camera control rows')
