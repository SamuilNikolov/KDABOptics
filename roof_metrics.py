"""Summarize only delivered camera frames, separating source rate from video cadence."""
from night_report import OUT,ROOT,read,write,export
import csv,numpy as np

def rows(file):
    with (OUT/file).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))

def measure(folder):
    t=read(folder/'trial.json')
    v=read(folder/'film.json')
    d=np.genfromtxt(folder/'timestamps.csv',delimiter=',',names=True)
    assert len(d)==t['stats']['n'] and set(v['serials'])<=set(d['serial'])
    dt=np.diff(d['receive'])
    age=1000*(d['receive']-d['capture'])
    serial=np.diff(v['serials'])
    assert dt.min()>=0 and age.min()>=0 and serial.min()>=0
    fps=len(dt)/dt.sum()
    assert abs(fps-t['stats']['delivery_fps'])<.01,(folder.name,fps,t['stats']['delivery_fps'])
    assert v['held_slots']==int((serial==0).sum()) and v['output_fps']==30
    streak=0;peak=0
    for hold in serial==0:
        streak=(streak+1) if hold else 0
        peak=max(streak,peak)
    assert abs(t['stats']['wall_speed']-1)<.02
    return dict(run=folder.parent.name,cameras=len(t['lenses']),actor=t['actor'],
        field=t['lenses']['cam0']['fov'],width=t['edge'],height=t['lenses']['cam0']['height'],
        fps=round(fps,3),fresh_captures=len(d),age95_ms=round(float(np.percentile(age,95)),2),
        gap95_ms=round(float(np.percentile(dt,95)*1000),2),gpu_skips=t['stats']['gpu_skips'],
        source_gaps=int(np.diff(d['serial']).sum()-len(dt)),video_frames=v['frames'],held=v['held_slots'],
        most_consecutive_held=peak),dt,age

def make():
    text=['# MicaPlex camera performance','',
        'Live capture rates include rendering, sensor processing, transfer and recording on this PC after tile loading. Each test ran at normal simulation speed. A six-camera update delivers all six sensors together. Measurements exclude monitor refresh.','',
        'The 30 fps videos reuse the latest complete frame when necessary. Age measures time from capture to receipt. The 95th percentile shows the age at or below which 95% of samples arrived. Each setting used one pass unless noted.','']
    data=[]
    for pattern,label,link in [('M6_roof_*','Runway at 1280 × 720','Rooftop.mp4'),('M7_gate_*','Runway at 1536 × 864','FineGate.mp4'),('R5_array*','Six simultaneous views','Array.html')]:
        cases=[]
        for p in sorted(ROOT.glob(pattern)):
            if read(p/'state.json',{}).get('stage')!='complete':continue
            for f in sorted(p.glob('*/trial.json')):cases.append(measure(f.parent))
        if not cases:continue
        dt=np.concatenate([v[1] for v in cases]); ages=np.concatenate([v[2] for v in cases])
        held=sum(v[0]['held'] for v in cases)
        n=sum(v[0]['video_frames'] for v in cases)
        status=f"{len(dt)/dt.sum():.2f} updates/s across {len(cases)} takes, {np.percentile(ages,95):.1f} ms pooled frame age at p95 and {held} held frames out of {n} ({100*held/n:.2f}%)."
        print(label.encode('ascii','replace').decode(),status)
        text+=['## ['+label+']('+link+')','',status,'',
            '| Subject or lens | Field | Sensor | Updates/s | Age p95 | Holds | Longest run of holds |',
            '|---|---:|---:|---:|---:|---:|---:|']
        for r,_,_ in cases:
            d=read(next((ROOT/r['run']).glob('*/trial.json')))
            subject=r['actor'] if r['cameras']==1 else ['Equidistant','Rectilinear','Equisolid','Stereographic'][d['lenses']['cam0']['projection']]
            text.append(f"| {subject} | {r['field']:g}° | {r['width']} × {r['height']} | {r['fps']:.2f} | {r['age95_ms']:.1f} ms | {r['held']} / {r['video_frames']} | {r['most_consecutive_held']} |")
            data.append(r)
        text+=['']
        text.append(f"Across this group the receiver missed {sum(r['source_gaps'] for r,_,_ in cases)} publication numbers. The renderer reported {sum(r['gpu_skips'] for r,_,_ in cases)} GPU skips.")
        text.append('')
        for r,_,_ in cases:
            if not r['source_gaps']:continue
            folder=next((ROOT/r['run']).glob('*/timestamps.csv')).parent
            log=np.genfromtxt(folder/'timestamps.csv',delimiter=',',names=True)
            gaps=np.flatnonzero(np.diff(log['serial'])>1)
            for idx in gaps:
                start=log['capture'][idx]-log['capture'][0]
                end=log['capture'][idx+1]-log['capture'][0]
                missed=int(log['serial'][idx+1]-log['serial'][idx]-1)
                text.append(f"During the {r['actor']} take, a {1000*(end-start):.1f} ms gap between received exposures began {start:.3f} s into the take. It spanned {missed} missing source frames.")
            text.append('')
    text+=['## How to read the comparisons','',
        'The lens angle uses the configured sensor fit. The six-view clips change tilt and sensor format along with projection. The measurements describe the complete configurations. The short 737 pass is a different trajectory from the runway sequence.','',
        'Source gaps count missing publication numbers. GPU skips count render opportunities without a published camera frame. Video holds are counted separately, including repeats caused by uneven frame spacing.','',
        '[Per-run data](roof_metrics.csv) · [Live preview timing](PreviewTiming.png) · [Camera gallery](index.html) · [Geometric coverage](array_coverage.csv) · [Projected aircraft spans](array_scale.csv) · [Simulated camera poses and intrinsics](camera_records.json)','',
        'Camera location, lens response, atmospheric settings, aircraft appearance and surface finishes still need a matched physical recording for validation. Geometry checks do not measure recognition accuracy.']
    print('gaps and skips',sum(r['source_gaps'] for r in data),sum(r['gpu_skips'] for r in data))
    export('roof_metrics.csv',data)
    write(OUT/'Benchmarks.md','\n'.join(text)+'\n')
if __name__=='__main__':make()
