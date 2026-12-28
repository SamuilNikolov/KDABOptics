"""Validate the published fixed-mount sensitivity table against the transfer replay."""
if __package__:
    from .check_resection import read
else:
    from check_resection import read


def check():
    data=read('mount',['offset_m','method'])
    keys=['case','method']
    eyes=read('template_optics',keys)
    radio=read('template_radio',keys+['shift_m'])
    methods=('pixels','independent10','independent25','shared10')
    levels=(-1.,-.5,-.25,-.2,-.1,-.05,0.,.05,.1,.2,.25,.5,1.)
    if len(data)!=len(methods)*len(levels):
        raise ValueError('wrong number of mount trials')
    for v in levels:
        group=[data[str(v),method] for method in methods]
        if group[0]!=group[3]:
            raise ValueError('common shift changed relative camera geometry')
        for r in group:
            if not (r['takes']==20 and r['accepted']<=20 and r['takes_false']<=r['accepted']
                    and r['outside20']<=r['late']<=r['accepted']*7
                    and r['trials']==5120==r['supported']+r['missing']+r['unsupported']
                    and r['supported']==r['false']+r['inside']+r['unresolved']+r['conflict']
                    and max(r['ahead40'],r['behind40'])<=r['supported']<=r['accepted']*256):
                raise ValueError('invalid optical or discrepancy count')
        for key in ('accepted','late','outside20','false','supported','ahead40','behind40','inside'):
            if not group[1][key]<=group[2][key]<=group[0][key]:
                raise ValueError('rejection increased coverage')
        for row,limit in zip(group[1:3],(.10,.25)):
            if abs(v)>limit and row['accepted']:
                raise ValueError('accepted an origin outside its bound')
            if abs(v)+.06<=limit and row!=group[0]:
                raise ValueError('rejected a guaranteed pass')
        if v in (0.,1.):
            k=('moving' if v==0. else 'coordinate_bias','confirmed')
            expected=radio[*k,'0']
            actual=group[0]
            if (actual['late']!=eyes[k]['late_supported'] or actual['outside20']!=eyes[k]['outside20']
                    or actual['false']!=expected['ahead']+expected['behind']
                    or actual['supported']!=expected['supported']
                    or actual['ahead40']!=radio[*k,'40']['ahead']
                    or actual['behind40']!=radio[*k,'-40']['behind']):
                raise ValueError('changed transfer control')
    return len(data)


if __name__=='__main__':
    print(f'checked {check()} independent center rows')
