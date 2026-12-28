"""Check clock reliability aggregates against earlier full-pass comparisons."""
if __package__:
    from .check_resection import read
else:
    from check_resection import read


def check():
    data=read('absolute_clock',['capture','case','bias_ms','policy'])
    base=read('persistent_radio',['capture','camera','onset','shift_m','method'])
    methods=('literal','uncapped','checked','zero_guard','margin200','both200','withhold')
    cases=[(s,'0') for s in ('nominal','missing','zero','stale')]
    cases+=[('age',str(b)) for b in (-600,-400,-200,-100,-50,50,100,200,400,600)]
    cases+=[('frame',str(b)) for b in (-600,-400,400,600)]
    count=len(data)
    for mode,n in [('simultaneous',20),('registered',29)]:
        k=(mode,'nominal')
        ref=base[*k,'none','0','paired']
        original=data[*k,'0','literal']
        if (any(ref[c]!=original[c] for c in set(ref)&set(original))
                or original['precise']!=ref['precise_late']
                or original['negative40']!=base[*k,'full','-40','paired']['behind']
                or original['positive40']!=base[*k,'full','40','paired']['ahead']):
            raise ValueError('absolute reference changed')
        for case,bias in cases:
            group={m:data.pop((mode,case,bias,m)) for m in methods}
            for method,r in group.items():
                ok=r['supported']
                false=r['ahead']+r['behind']
                if not (r['takes']==n and r['trials']==n*256==ok+r['missing']+r['unsupported']
                        and false+r['inside']+r['unresolved']==ok<=ref['supported']
                        and r['takes_alerted']<=r['takes_supported']<=n
                        and r['takes_supported']<=ok<=256*r['takes_supported']
                        and r['false_outside']<=min(r['missed_time'],false)
                        and r['precise']<=r['inside'] and r['reverse40']<=false
                        and max(r[c] for c in ('fallback','missed_time','negative40','positive40',
                                              'conflict'))<=ok):
                    raise ValueError('inconsistent counts')
                if not r['conflict']<=r['conflicts_scheduled']<=n*256:
                    raise ValueError('clock conflict counts')
                if method not in ('uncapped','withhold') and ok!=ref['supported']:
                    raise ValueError('a finite fallback should preserve support')
                if method=='withhold':
                    before=group['zero_guard']
                    if (r['conflict'] or ok!=before['supported']-before['conflict']
                            or r['conflicts_scheduled']!=before['conflicts_scheduled']
                            or any(r[k]>before[k] for k in ('ahead','behind','inside','unresolved',
                                                           'precise','negative40','positive40'))):
                        raise ValueError('invalid veto on incompatible timing')
                if method=='uncapped' and (r['conflict'] or r['fallback']):
                    raise ValueError('accepted a missing or contradictory clock')
                if case in ('nominal','missing') and (r['missed_time'] or r['conflict']):
                    raise ValueError('valid clock lost elapsed time')
                if case=='stale' and method in ('literal','uncapped') and r['missed_time']:
                    raise ValueError('accurate late age missed')
                if case=='zero' and method in ('zero_guard','margin200','both200','withhold') and r['missed_time']:
                    raise ValueError('default zero retained')
                if case=='stale' and method=='withhold' and ok:
                    raise ValueError('impossible ceiling accepted')
                if case=='age' and abs(int(bias))<=200 and method in ('margin200','both200'):
                    if r['missed_time'] or r['conflict']:
                        raise ValueError('declared margin lost a bounded clock')
            for narrow,wide in [('checked','zero_guard'),('margin200','both200')]:
                for field in ('ahead','behind','inside','negative40','positive40','reverse40',
                              'precise','missed_time','takes_alerted'):
                    if group[wide][field]>group[narrow][field]:
                        raise ValueError('wider range added evidence')
    if data:
        raise ValueError('unexpected clock scenarios')
    return count


if __name__=='__main__':
    print(f'checked {check()} clock reliability rows')
