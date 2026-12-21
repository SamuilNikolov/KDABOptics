"""Observed fallback duty, real-time delivery and geometric differences at fixed poses."""
from night_report import ROOT,read,export
from depth_stills import compare
from itertools import groupby
import numpy as np

def duty():
    rows=[]
    for d in sorted([*ROOT.glob("J_rig*"),*ROOT.glob("J2_rig*")]):
        if read(d/'state.json',{}).get('stage')!='complete':continue
        request='--parallax' in read(d/'request.json')['arguments']
        for trace in sorted(d.glob('*/timestamps.csv')):
            p=trace.parent
            data=np.loadtxt(trace,skiprows=1,delimiter=',')
            cap,pub,recv,seconds,serial,tick=data.T
            assert np.all(np.diff(recv)>0)
            mask=np.zeros(len(serial),bool)
            if request:
                ids,enabled=np.loadtxt(p/'fleet_mode.csv',delimiter=',',skiprows=1).T
                assert np.array_equal(ids,serial)
                mask=enabled.astype(bool)
                m=read(p/'fleet_mode.json')
                assert m['n']==len(serial) and m['enabled']==mask.sum()
                assert m['transitions']==np.count_nonzero(np.diff(mask))
            gap=np.diff(recv)
            def fps(t):
                if not t.any():return ''
                return round(1/gap[t].mean(),3)
            switches=(mask[1:]!=mask[:-1])
            # Use wall time to avoid weighting the fastest periods most heavily.
            rows.append(dict(run=d.name,take=p.name,duration_s=round(gap.sum(),3),
                scene_speed=round((seconds[-1]-seconds[0])/(cap[-1]-cap[0]),4),
                actual_shared_time_pct=round(100*gap[mask[:-1]].sum()/gap.sum(),3),
                changes=int(switches.sum()),peak_transition_gap_ms=round(gap[switches].max()*1000,3) if switches.any() else '',
                fps=fps(gap>0),independent_fps=fps(~mask[:-1]&~mask[1:]),
                shared_fps=fps(mask[:-1]&mask[1:]),p95_age_ms=round(np.percentile(recv-cap,95)*1000,2),
                serial_skips=int(np.diff(serial).sum()-len(gap))))
    if rows:export('fleet_duty.csv',rows)
    return rows

def film_continuity():
    rows=[]
    for d in sorted(ROOT.glob('J*_rigfilm*')):
        if read(d/'state.json',{}).get('stage')!='complete':continue
        p=d/'00_B739_ring'
        trial=read(p/'trial.json')
        trace=np.genfromtxt(p/'timestamps.csv',names=True,delimiter=',')
        film=read(p/'film.json')
        serials=np.array(film['serials'])
        indices=np.searchsorted(trace['serial'],serials)
        assert np.all(trace['serial'][indices]==serials)
        ages=trace['receive']-trace['capture']
        runs=[sum(1 for _ in g) for _,g in groupby(serials)]
        cadence=np.diff(trace['scene_s'][indices])
        assert np.all(cadence>=0)
        rows.append(dict(run=d.name,eye_edge=trial['edge'],fleet_cube=trial.get('fleet_cube',trial['cube']),
            grid=trial['grid'],method='adaptive' if (p/'fleet_mode.csv').exists() else 'independent',
            fps=round(trial['stats']['delivery_fps'],2),missed=trial['stats']['skipped'],
            p95_age_ms=round(1000*np.percentile(ages,95),2),
            held_percent=round(100*film['held_slots']/len(serials),2),
            longest_display_ms=round(max(runs)*1000/film['output_fps'],1),
            p95_step_ms=round(np.percentile(cadence,95)*1000,2),worst_step_ms=round(cadence.max()*1000,2)))
    if rows:export('ring_recording.csv',rows)
    return rows

def quality():
    rows=compare()
    out=[]
    for mode in ['independent','reprojected']:
        for band,low,high in [('all',0,np.inf),('near',0,800),('far',800,np.inf)]:
            items=[r for r in rows if r['mode']==mode and low<=r['distance_m']<high]
            if not items:continue
            ref=sum(r['reference_variation'] for r in items)
            test=sum(r['test_variation'] for r in items)
            out.append(dict(mode=mode,band=band,views=len(items),
                poses=len(set(r['offset'] for r in items)),
                median_mae=round(float(np.median([r['mae'] for r in items])),4),
                worst_mae=max(r['mae'] for r in items),peak=max(r['peak'] for r in items),
                worst_p99=max(r['p99'] for r in items),
                worst_area_pct_above_8=max(r['pct_above_8'] for r in items),
                total_variation_ratio=round(test/ref,5) if ref else ''))
    if out:export('fleet_roi.csv',out)
    return out

if __name__=='__main__':
    for item in duty()+quality()+film_continuity():print(*item.values())
