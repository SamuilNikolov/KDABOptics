"""Test the delivered ring parameters against a deterministic, equal-solid-angle sky grid."""
from night_report import ROOT,read,export
from optics import lens_from_record, np
from flight import Fleet
from optics import axes

def sample_coverage(eyes):
    # Midpoints with 0.5 degree azimuth and 1/120 steps in sin(elevation).
    # Use independent probes on the horizon and zenith, where clipping is easiest to miss.
    az=np.deg2rad((np.arange(720)+.5)*.5)
    z=np.r_[0,(np.arange(120)+.5)/120.,1.]
    horiz=np.sqrt(1.-z*z)[:,None]
    xyz=np.stack([horiz*np.sin(az),horiz*np.cos(az),np.broadcast_to(z[:,None],(len(z),len(az)))],-1)
    counts=np.zeros(xyz.shape[:2],'i')
    for eye in eyes:
        _,inside=eye.project(xyz+eye.eye)
        counts+=inside
    sky=counts[1:-1]
    return dict(sky_pct=round(float((sky>0).mean()*100),4),stereo_sky_pct=round(float((sky>=2).mean()*100),4),
        min_sky_eyes=int(sky.min()),min_horizon_eyes=int(counts[0].min()),zenith_eyes=int(counts[-1].min()),
        horizon_pct=round(float((counts[0]>=1).mean()*100),3),min_observed_eyes=int(counts.min()))

def study_ring(prefix='P_ring',filename='coverage.csv'):
    rows=[];fleet=Fleet();known={}
    for path in sorted(ROOT.glob(prefix+'*/00_B739_ring/trial.json')):
        folder=path.parent;stage=folder.parent
        if read(stage/'state.json',{}).get('stage')!='complete':continue
        test=read(path)
        eyes=[lens_from_record(dict(edge=test['edge'],cameras=test['lenses']),i,cropped=True) for i in range(6)]
        cam=test['lenses']['cam0']
        assert all(x.w==eyes[0].w and x.h==eyes[0].h for x in eyes)
        z=np.array([c.eye for c in eyes]);radius=np.linalg.norm(z-z.mean(0),axis=1)
        assert np.max(abs(radius-.12))<.001
        timeline=np.loadtxt(folder/'timestamps.csv',delimiter=',',skiprows=1)
        pose=fleet.at(timeline[:,3])['B739']
        centers=pose[:,:3]+np.array([axes(*a)[2] for a in pose[:,3:6]])*4.7
        present=np.array([eye.project(centers)[1] for eye in eyes]).sum(0)
        film=read(folder/'film.json');perf=test['stats']
        rows.append(dict(tag=stage.name,model=['equidistant','rectilinear','equisolid','stereographic'][cam['projection']],
          fit=['inscribed','width','diagonal'][cam['fit']],fov=cam['fov'],width=eyes[0].w,height=eyes[0].h,
          pitch_deg=round(float(np.degrees(np.arcsin(eyes[0].R[0,2]))),3),**sample_coverage(eyes),
          center_min_views=int(present.min()),center_2plus_pct=round(float(100*(present>=2).mean()),2),
          delivery_fps=round(perf['delivery_fps'],3),p95_age_ms=round(perf['p95_age_ms'],2),
          unique_recorded_frames=film['distinct_source_frames'],recorded_frames=film['frames'],held=film['held_slots']))
    export(filename,rows)
    return rows
if __name__=='__main__':
    for row in study_ring():print(row)
