"""Balanced repeated throughput trials with six rendered eyes, one recorded at native size.
Compute percentiles within runs before pooling. Never bridge gaps between tests.
"""
from night_report import ROOT,read,export
from native_view import optics
from itertools import groupby
import numpy as np,sys

def analyze(run):
    assert read(run/'state.json')['stage']=='complete'
    folder=run/'00_B739_ring'
    d=read(folder/'trial.json')
    stats=d['stats']
    optics_data=optics(d)
    film=read(folder/'film.json')
    assert film['camera_indices']==[0] and film['output_fps']==30 and stats['wall_speed']>.98
    assert len(d['lenses'])==6 and d['cube']==d['edge']
    for i,c in d['lenses'].items():
        assert c['projection']==2 and c['fit']==1 and c['fov']==190 and c['height']==d['edge'] and c['electrons']==0
        assert abs(np.degrees(np.arcsin(c['forward'][2]))-12)<.0001
    t=np.genfromtxt(folder/'timestamps.csv',delimiter=',',names=True)
    assert np.all(np.diff(t['serial'])>0)
    serial=np.array(film['serials'])
    assert (np.diff(serial)>=0).all()
    idx=np.searchsorted(t['serial'],serial)
    assert np.array_equal(t['serial'][idx],serial)
    slots=np.array([sum(1 for _ in g) for _,g in groupby(serial)])
    assert slots.sum()==film['frames'] and slots.sum()-len(slots)==film['held_slots']
    diff_ms=1000*np.diff(t['scene_s'][idx])
    age_ms=1000*(t['receive']-t['capture'])
    delivery_ms=1000*np.diff(t['receive'])
    assert abs(1000/delivery_ms.mean()-stats['delivery_fps'])<.001
    row=dict(run=run.name,edge=d['edge'],center_px_deg=optics_data['central_px_per_deg'],
        fps=stats['delivery_fps'],speed=stats['wall_speed'],source_count=len(t),
        source_skips=stats['skipped'],gpu_skips=stats['gpu_skips'],frames=len(serial),
        holds=film['held_slots'],longest_ms=1000*max(slots)/30)
    return row,(age_ms,delivery_ms,diff_ms)

def percentiles(series):
    age,gap,step=series
    return dict(p95_age_ms=round(float(np.percentile(age,95)),2),p95_receive_interval_ms=round(float(np.percentile(gap,95)),2),
        p95_movie_step_ms=round(float(np.percentile(step,95)),2),max_movie_step_ms=round(float(np.max(step)),2))

def summarize(runs,save=True):
    all_rows=[];summary=[]
    for width,dirs in runs.items():
        samples=[analyze(p) for p in dirs]
        if not samples:continue
        rows,intervals=zip(*samples)
        assert all(r['edge']==width for r in rows)
        for r,series in samples:
            all_rows.append(dict(r,**percentiles(series)))
        total=lambda k:sum(r[k] for r in rows)
        q=lambda k:round(float(np.median([r[k] for r in rows])),3)
        summary.append(dict(sensor_px=width,cube_px=width,active_eyes=6,recorded_eyes=1,
            repeats=len(rows),center_px_deg=q('center_px_deg'),median_fps=q('fps'),
            min_fps=round(min(r['fps'] for r in rows),3),max_fps=round(max(r['fps'] for r in rows),3),
            speed=q('speed'),samples=total('source_count'),gaps=total('source_skips'),gpu_skips=total('gpu_skips'),
            slots=total('frames'),repeats_in_movie=total('holds'),hold_pct=round(100*total('holds')/total('frames'),2),
            longest_ms=round(max(r['longest_ms'] for r in rows),2),
            **percentiles([np.concatenate(group) for group in zip(*intervals)])))
    if save and summary:
        export('native_runs.csv',all_rows)
        export('native_pace.csv',summary)
    return summary

if __name__=='__main__':
    if '--test' in sys.argv:
        runs={w:[ROOT/f'N3_eye{w}_0'] for w in [768,1024]}
        data=summarize(runs,False)
    else:
        runs={w:[d for d in sorted(ROOT.glob(f'N5_pace{w}_*')) if read(d/'state.json',{}).get('stage')=='complete']
              for w in (768,896,1024)}
        data=summarize(runs)
    for r in data:print(*r.values())
