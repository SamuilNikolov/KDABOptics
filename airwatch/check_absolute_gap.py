"""Validate the full-pass displacement experiment without footage or dependencies."""
from itertools import product

if __package__:
    from .check_resection import read
else:
    from check_resection import read


def check():
    prefix=['capture','camera']
    optical=read('persistent_optics',prefix)
    radio=read('persistent_radio',prefix+['onset','shift_m','method'])
    survey=read('persistent_survey',prefix+['shared','check'])
    pose=['capture','error','amount','onset_s']
    prior=read('pose_optics',pose)
    baseline=read('pose_radio',pose+['shift_m'])
    original={'nominal':('nominal','0.0'),'left':('yaw_deg','-0.02'),'right':('yaw_deg','0.02')}
    cameras=(*original,'short','long','fine','mixed','origin')
    methods=('change','unlinked','camera','paired','sustained','padded')
    faults=(('full','-120'),('full','-40'),('none','0'),('full','40'),
            ('full','120'),('step','-40'),('step','40'))
    labels=('ahead','behind','inside','unresolved','conflict')
    total=len(optical)+len(radio)+len(survey)
    for mode,n in [('simultaneous',20),('registered',29)]:
        for case in cameras:
            key=mode,case
            o=optical[key]
            if not (o['takes']==n and o['epochs']==n*12==o['supported']+o['unsupported']+o['missing']
                    and o['outside20']<=o['supported'] and o['correct']<=o['voted']<=o['supported']
                    and o['shared']+o['lost']==optical[mode,'nominal']['supported']
                    and o['shared']+o['gained']==o['supported']):
                raise ValueError('position accounting')
            if case in original:
                k=(mode,*original[case],'0')
                if any(prior[k][col]!=val for col,val in o.items()):
                    raise ValueError('original track baseline changed')
                for onset,amount in faults:
                    if onset!='full':
                        b=baseline[*k,amount]
                        a=radio[*key,onset,amount,'change']
                        if any(a[c]!=b[c] for c in set(a)&set(b)):
                            raise ValueError('change baseline changed')
            unshifted=radio[*key,'none','0','paired']
            for method,(when,shift) in product(methods,faults):
                r=radio[*key,when,shift,method]
                ok=r['supported']
                if not (r['takes']==n and r['trials']==n*256==ok+r['unsupported']+r['missing']
                        and sum(r[c] for c in labels)==ok and r['conflict']==0
                        and r['takes_alerted']<=r['takes_supported']<=n
                        and r['takes_supported']<=ok<=r['takes_supported']*256
                        and r['large_inside']<=min(r['inside'],r['large_error'])
                        and r['large_error']<=ok and r['precise_late']<=ok
                        and all(r[c]==unshifted[c] for c in ('supported','takes_supported','missing',
                                                             'unsupported','large_error'))):
                    raise ValueError('history accounting')
                if method in ('sustained','padded'):
                    p=radio[*key,when,shift,'paired']
                    if any(r[c]>p[c] for c in ('ahead','behind','inside','precise_late','large_inside')):
                        raise ValueError('widening added decisions')
                if method not in ('change','sustained') and when=='step':
                    if r!=radio[*key,'full',shift,method]:
                        raise ValueError('early offset leaked into late statistic')
            for method in methods[1:]:
                rows=[radio[*key,when,s,method] for when,s in faults[:5]]
                if any(a['ahead']>b['ahead'] or a['behind']<b['behind'] for a,b in zip(rows,rows[1:])):
                    raise ValueError('nonmonotone absolute discrepancy')
            for share,test in product(('0.0','0.5','0.9','1.0'),('pixels','mount')):
                g=survey[*key,share,test]
                if not (g['takes']==n and g['trials']==256*n and g['epochs']==n*12
                        and g['accepted']<=n and g['positions']<=min(o['supported'],g['accepted']*12)
                        and g['outside20']<=min(o['outside20'],g['positions'])
                        and g['false']+g['inside']+g['unresolved']==g['supported']
                        and max(g['negative40'],g['positive40'])<=g['supported']
                        and g['supported']<=min(unshifted['supported'],g['accepted']*256)):
                    raise ValueError('survey accounting')
                if test=='mount' and any(v>survey[*key,share,'pixels'][c] for c,v in g.items()):
                    raise ValueError('mount created a pass')
                if case=='nominal' and g!=survey[*key,'0.0',test]:
                    raise ValueError('sharing changed the nominal gate')
                if g['accepted']==n and (g['supported']!=unshifted['supported']
                    or g['false']!=unshifted['ahead']+unshifted['behind']
                    or g['positive40']!=radio[*key,'full','40','paired']['ahead']
                    or g['negative40']!=radio[*key,'full','-40','paired']['behind']):
                    raise ValueError('all-pass survey changed counts')
    if (len(optical),len(radio),len(survey))!=(16,672,128):
        raise ValueError('incomplete or extra scenarios')
    return total


if __name__=='__main__':
    print(f'checked {check()} full-pass comparison rows')
