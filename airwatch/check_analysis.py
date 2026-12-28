"""Audit paired summary counts using only public aggregates and the standard library."""
from .check_resection import read


def check():
    keys=['capture','weather','detector']
    groups=read('analysis_states',keys)
    data=read('analysis_conditions',keys+['method'])
    pairs=read('analysis_pairs',keys+['method','shift_m'])
    size=len(groups)+len(data)+len(pairs)
    methods=('change','unlinked','camera','paired','sustained','padded','withhold')
    prior=read('persistent_radio',['capture','camera','onset','shift_m','method'])
    optics=read('persistent_optics',['capture','camera'])
    timing=read('absolute_clock',['capture','case','bias_ms','policy'])
    for mode in ('simultaneous','registered'):
        batch=[k for k in groups if k[0]==mode]
        for name in ('takes','supported','missing','unsupported','voted','correct','outside20'):
            if sum(groups[k][name] for k in batch)!=optics[mode,'nominal'][name]:
                raise ValueError('optical baseline mismatch')
        for method in methods:
            rows=[data[*k,method] for k in batch]
            base=(prior[mode,'nominal','none','0',method] if method!='withhold' else
                  timing[mode,'nominal','0','withhold'])
            for name in ('takes','supported','missing','unsupported','inside','unresolved'):
                if sum(r[name] for r in rows)!=base[name]:
                    raise ValueError('nominal counts changed')
            if sum(r['false_directions'] for r in rows)!=base['ahead']+base['behind']:
                raise ValueError('false count mismatch')
            for when in ('full','step'):
                for s,label,outcome in [('-40','negative40','behind'),('40','positive40','ahead')]:
                    count=sum(r[when+'_'+label] for r in rows)
                    ref=(base[label] if method=='withhold' else prior[mode,'nominal',when,s,method][outcome])
                    if count!=ref:
                        raise ValueError('injected direction mismatch')
    for k,g in groups.items():
        if not (g['scheduled']==12*g['takes']==g['supported']+g['unsupported']+g['missing']
                and g['correct']<=g['voted']<=g['supported'] and g['outside20']<=g['supported']):
            raise ValueError('invalid image groups')
        base=data[*k,'unlinked']
        for method in methods:
            r=data.pop((*k,method))
            ok=r['supported']
            if not (r['takes']==g['takes'] and r['paths']==g['paths'] and 1<=r['draw_streams']<=g['paths']
                    and r['scheduled']==r['takes']*256==r['missing']+r['unsupported']+ok
                    and ok==base['supported']==r['inside']+r['false_directions']+r['unresolved']):
                raise ValueError('invalid method coverage')
            if method in ('camera','paired','withhold'):
                for s,name in [('-40','full_negative40'),('40','full_positive40')]:
                    p=pairs.pop((*k,method,s))
                    if not (p['matched']==ok==sum(p[c] for c in ('both_correct','improved','lost','neither_correct'))
                            and p['both_correct']+p['improved']==r[name]
                            and p['both_correct']+p['lost']==base[name]
                            and p['contributing_takes']<=g['takes']
                            and p['contributing_takes']<=ok<=p['contributing_takes']*256):
                        raise ValueError('paired margins do not match')
    if len(groups)!=11 or pairs or data:
        raise ValueError('unexpected conditions')
    field=read('analysis_field',['method'])
    size+=len(field)
    for method in ('gradient_choice','silhouette_jet_family','raw_family_vote','display_family'):
        r=field.pop((method,))
        if not (r['frames']==449==r['correct']+r['wrong']+r['withheld']
                and r['other']<=r['wrong']
                and r['correct']==r['both_correct']+r['improved']
                and r['wrong']==r['both_wrong']+r['lost']
                and r['correct']+r['wrong']==r['shared_calls']):
            raise ValueError('field votes or matched counts inconsistent')
    if field:
        raise ValueError('unexpected field method')
    return size


if __name__=='__main__':
    print(f'checked {check()} grouped outcomes')
