"""Validate camera error trials and cross-check against independent published runs."""
if __package__:
    from .check_resection import read
else:
    from check_resection import read


def check():
    keys=['capture','error','amount','onset_s']
    eye=read('pose_optics',keys)
    radio=read('pose_radio',keys+['shift_m'])
    limits=read('pose_limits',['capture','factor','hypotheses','shift_m'])
    archived=read('moving_optics',['group','delivery'])['all','processed']
    jitter=read('moving_radio',['group','delivery','age','shift_m'])
    cases=[('nominal','0.0','0')]
    for condition,level in (('yaw_deg','0.02'),('zoom_pct','1.0'),('spacing_m','1.0')):
        for when in (('0',) if condition=='spacing_m' else ('0','8')):
            cases.extend((condition,sign+level,when) for sign in ('','-'))
    size=len(eye)+len(radio)+len(limits)
    for mode,n,epoch_count in [('simultaneous',20,180),('registered',29,222)]:
        for case in cases:
            r=eye.pop((mode,*case))
            if not (r['takes']==n and r['epochs']==12*n==r['missing']+r['unsupported']+r['supported']
                    and r['shared']+r['gained']==r['supported'] and r['shared']+r['lost']==epoch_count
                    and r['outside20']<=r['supported'] and r['key_changed']<=n
                    and (case[-1]=='0' or r['key_changed']==0)):
                raise ValueError('inconsistent camera estimates')
            if case==cases[0] and (r['lost'] or r['gained'] or r['key_changed']):
                raise ValueError('unmatched baseline')
            # Motion study pairs against fixed detections. Here the reference
            # is the stabilized camera at nominal calibration.
            relative={'shared','lost','gained','new_outside20','recovered20'}
            if mode=='registered' and case==cases[0] and any(
                    r[k]!=v for k,v in archived.items() if k not in relative):
                raise ValueError('nominal run differs from moving replay')
        envelope=('envelope','0.0','0')
        for shift in ('-120','-40','0','40','120'):
            guard=radio.pop((mode,*envelope,shift))
            previous=None
            for factor,count in zip(('0.0','0.1','0.25','0.5','1.0'),('1','11','21','31','41')):
                r=limits.pop((mode,factor,count,shift))
                if not (r['takes']==n and r['trials']==n*256==r['missing']+r['unsupported']+r['supported']
                        and r['supported']==sum(r[k] for k in ('inside','ahead','behind','unresolved','conflict'))
                        and r['takes_inside']<=r['takes_supported']<=n
                        and r['takes_alerted']<=r['takes_supported']
                        and r['supported']<=256*r['takes_supported']):
                    raise ValueError('inconsistent precision counts')
                if previous is None:
                    base=radio[mode,*cases[0],shift]
                    if any(r[k]!=v for k,v in base.items()):
                        raise ValueError('single calibration changed nominal baseline')
                elif any(r[k]>previous[k] for k in ('supported','ahead','behind','inside',
                                                     'takes_supported','takes_alerted','takes_inside')):
                    raise ValueError('adding a hypothesis allowed a new decision')
                previous=r
            if any(previous[k]>guard[k] for k in ('supported','ahead','behind','inside')):
                raise ValueError('interior samples weakened the envelope')
            total=0
            for c in [*cases,envelope]:
                r=radio.pop((mode,*c,shift)) if c!=envelope else guard
                if c==cases[0]:
                    total=r['supported']
                    if mode=='registered':
                        ref=jitter['all','processed','jitter',shift]
                        if any(r[k]!=ref[k] for k in set(r)&set(ref)):
                            raise ValueError('nominal radio differs from moving replay')
                if not (r['takes']==n and r['trials']==n*256==r['missing']+r['unsupported']+r['supported']
                        and r['supported']==sum(r[k] for k in ('inside','ahead','behind','unresolved','conflict'))
                        and r['alerts_on_nominal_clear']<=r['shared']<=min(total,r['supported'])
                        and guard['supported']<=r['shared']):
                    raise ValueError('invalid control counts')
                if any(guard[k]>r[k] for k in ('inside','ahead','behind')):
                    raise ValueError('envelope allowed an unsupported decision')
                if shift=='0' and (c==cases[0] or c==envelope) and r['alerts_on_nominal_clear']:
                    raise ValueError('impossible new alarm')
    if eye or radio or limits:
        raise ValueError('unexpected rows')
    return size


if __name__=='__main__':
    print(f'checked {check()} camera sensitivity rows')
