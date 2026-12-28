"""Verify the matched focal sensitivity tables using only public summaries."""
if __package__:
    from .check_resection import read
else:
    from check_resection import read


def check():
    ab=read('focal_ambiguity',['shift_m'])
    mark=read('focal_landmarks',['shift_m','bias_deg'])
    bias=read('focal_mark_bias',['window','dx_px','shift_m'])
    shifts={'-100','-40','-20','0','20','40','100'}
    if (set(ab)!={(s,) for s in shifts} or len(mark)!=len(shifts)
            or {s for s,_ in mark}!=shifts):
        raise ValueError('incomplete control set')
    base=ab['0',]
    if any(base[k] for k in ('max_focal_pct','max_accel_mps2','max_speed_change_mps')):
        raise ValueError('invalid straight flight')
    for (s,angle),r in mark.items():
        v=ab[s,]
        if not (abs(float(angle))<3. and v['frames']==629 and r['train']==14 and r['checks']==7
                and r['aligned_train_px']>=r['fit_train_px']
                and v['max_span_change_px']==0.
                and v['rms_span_residual_px']==base['rms_span_residual_px']
                and abs(v['probe_speed_mps']-base['probe_speed_mps'])<=v['max_speed_change_mps']+.0001):
            raise ValueError('inconsistent approach metrics')
        if s!='0' and (v['probe_speed_mps']-base['probe_speed_mps'])*float(s)>=0.:
            raise ValueError('incorrect path convergence')
        if r['fit_check_px']!=bias.pop(('all','0',s))['check_rms_px']:
            raise ValueError('nose check differs from control')
        for scope in ('all','late'):
            for dx in ('-1','1'):
                if bias.pop((scope,dx,s))['check_rms_px'] is None:
                    raise ValueError('missing mark perturbation')
    if bias:
        raise ValueError('unexpected mark perturbation')


if __name__=='__main__':
    check()
    print('verified 49 aggregate rows from the focal sensitivity study')
