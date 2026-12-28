"""Reconcile camera transfer controls using published aggregate records alone."""
if __package__:
    from .check_resection import read
else:
    from check_resection import read


def check():
    eye=read('template_optics',['case','method'])
    radio=read('template_radio',['case','method','shift_m'])
    old=read('pose_radio',['capture','error','amount','onset_s','shift_m'])
    cases=('static','moving','neighbor','wrong_center','coordinate_bias','principal','label_bias')
    modes=('unchanged','background','survey','confirmed')
    for case in cases:
        for method in modes:
            r=eye[case,method]
            if not (r['takes']==20 and r['accepted']<=20
                    and r['epochs']==240==r['supported']+r['missing']+r['unsupported']
                    and r['outside20']<=r['late_supported']<=7*r['accepted']
                    and r['supported']-r['late_supported']==72
                    and r['shared']+r['lost']==180 and r['shared']+r['gained']==r['supported']):
                raise ValueError(f'invalid optical values at {case}, {method}')
            if method=='confirmed' and r['accepted']>eye[case,'background']['accepted']:
                raise ValueError('confirmation created an unmatched solution')
            prior=None
            for shift in ('-120','-40','0','40','120'):
                row=radio[case,method,shift]
                n=row['supported']
                if not (row['takes']==20 and row['trials']==5120==row['missing']+n+row['unsupported']
                        and n==sum(row[k] for k in ('ahead','behind','inside','unresolved','conflict'))
                        and row['alerts_on_nominal_clear']<=row['shared']<=n<=r['accepted']*256
                        and row['takes_alerted']<=r['accepted']):
                    raise ValueError('inconsistent radio partitions')
                if prior and (prior['supported']!=n or prior['behind']<row['behind']
                              or prior['ahead']>row['ahead']):
                    raise ValueError('nonmonotone shift sequence')
                if case=='static' and method=='unchanged':
                    baseline=old['simultaneous','nominal','0.0','0',shift]
                    if any(row[k]!=v for k,v in baseline.items()):
                        raise ValueError('unperturbed baseline changed')
                if method=='confirmed':
                    before=radio[case,'background',shift]
                    if any(row[k]>before[k] for k in ('ahead','behind','inside','supported')):
                        raise ValueError('confirmation added decisions')
                prior=row
    for a,b,m in [('moving','label_bias','background'),('moving','neighbor','survey'),
                  ('wrong_center','coordinate_bias','background')]:
        if eye[a,m]!=eye[b,m]:
            raise ValueError('unused data changed optical outputs')
    if len(eye)!=28 or len(radio)!=140:
        raise ValueError('wrong row count')
    return len(eye)+len(radio)


if __name__=='__main__':
    print(f'checked {check()} template challenge rows')
