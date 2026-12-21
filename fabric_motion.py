"""Check motion inside the known wind fixture window, relative to a static control.
No segmentation. All positions are projections of the fixture's own coordinates.
"""
from night_report import ROOT,OUT,read,export
import csv,cv2,numpy as np
cv2.setNumThreads(1)

def scan():
    with (OUT/'wind_geometry.csv').open(encoding='utf-8-sig') as f:
        controls=[row for row in csv.DictReader(f) if row['visible_gate']=='1']
    report=[]
    for a in controls:
        run='S2_'+a['tag']
        folder=ROOT/run/'00_DA42_rotate'
        if read(folder.parent/'state.json',{}).get('stage')!='complete':continue
        t=read(folder/'trial.json')
        film=read(folder/'film.json')
        assert film['size'][0]==1936 and t['edge']==1280
        assert t['weather']['wind_indicators']==4
        rate=944/1280
        # Film's credited 2-wide presentation, left frame is 944 x 531.
        x,y=np.round([16+rate*float(a['x']),96+rate*float(a['y'])]).astype(int)
        vid=cv2.VideoCapture(str(folder/'Live.mp4'),cv2.CAP_FFMPEG,[cv2.CAP_PROP_N_THREADS,2])
        series=[]
        while True:
            ok,img=vid.read()
            if not ok:break
            series.append(img[y-21:y+39,x-47:x+47].copy())
        vid.release()
        assert len(series)==film['frames']
        # Only the first six seconds are unobstructed. The DA42 passes
        # through the projected window near 8.3 s on this trajectory.
        data=np.stack(series[:6*film['output_fps']]).astype('f')
        diff=np.abs(np.diff(data,axis=0)).mean(axis=3)
        motion=diff[:,6:56,5:89].mean(axis=(1,2))
        static=diff[:,:6,:].mean(axis=(1,2))
        row=dict(run=run,expected_dx=round(float(a['dx']),2),expected_dy=round(float(a['dy']),2),
            frames=len(series),measured_frames=len(data),held=film['held_slots'],fps=round(t['stats']['delivery_fps'],2),
            motion_mean=round(float(motion.mean()),4),motion_p95=round(float(np.percentile(motion,95)),4),
            motion_max=round(float(motion.max()),4),peak_change_frame=int(motion.argmax()+1),
            control_mean=round(float(static.mean()),4),p99_temporal_sd=round(float(np.percentile(data.std(axis=0),99)),4))
        report.append(row)
    if report:export('fabric_motion.csv',report)
    return report
if __name__=='__main__':
    for r in scan():print(*r.values())
