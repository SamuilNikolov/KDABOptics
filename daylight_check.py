"""Matched daytime haziness sweep on registered stationary and live sensor frames.
Projected hull coverage is from simulation geometry. The measurements include the
runway, sensor noise, haze, local sky contrast and foreground obstructions.
"""
from solar_check import ROOT,read,export,Fleet,axes,lens_of,raster,mesh,np,cv2
import csv,functools
cv2.setNumThreads(1)

@functools.lru_cache(None)
def silhouette(actor,time):
    path=ROOT/f'N4_rgb_runway{actor}'/f'00_{actor}_departure'
    lens=lens_of(read(path/'trial.json'),0)
    pose=fleet.at(time)[actor]
    vertices,faces=shape(actor)
    xyz=pose[:3]+vertices@axes(*pose[3:])
    uv,inside=lens.project(xyz)
    assert inside.all()
    mask=raster(lens,xyz,faces,scale=5)
    # Compare to the adjacent field, separating the optical footprint by 3 px.
    hit=mask>.66
    shell=(mask>.06).astype('uint8')
    dilate=lambda k:cv2.dilate(shell,np.ones((k,k),'uint8')).astype(bool)
    outer=dilate(23)&~dilate(7)
    assert hit.sum()>50 and outer.sum()>100
    return np.where(hit),np.where(outer),np.linalg.norm(pose[:3]-lens.eye),np.ptp(uv[:,0])

shape=functools.lru_cache(None)(mesh)
def audit(p,actor,center):
    t=read(p/'trial.json')
    c=t['lenses']['cam0']
    w=t['weather']
    lens=lens_of(t,0)
    ref=read(ROOT/f'N4_rgb_runway{actor}'/p.name/'trial.json')
    for key in ['enu','forward','right','up','ev','electrons','fov','height','sigma_center_px','sigma_rim_px']:
        assert np.allclose(ref['lenses']['cam0'][key],c[key])
    for key in ['sun_azimuth','sun_elevation','sky_factor','shimmer_urad']:
        assert np.isclose(w[key],ref['weather'][key])
    times=np.genfromtxt(p/'timestamps.csv',names=True,delimiter=',')['scene_s']
    for key,stamp in [('Start',times[0]),('Camera0',center),('End',times[-1])]:
        start=0 if key=='Camera0' else (lens.w-lens.h)//2
        assert lens.w==1280 and lens.h==720
        img=cv2.imdecode(np.fromfile(p/(key+'.png'),np.uint8),0)[start:start+lens.h]
        assert img.shape==(720,1280)
        body,field,dist,span=silhouette(actor,stamp)
        subject=img[body].astype('f')
        background=img[field].astype('f')
        # Local edge energy and background spread still include non-aircraft texture.
        contrast=subject-np.median(background)
        yield dict(run=p.parent.name,actor=actor,frame=key,scene_s=round(float(stamp),5),
            range_m=round(float(dist),1),span_px=round(float(span),2),area_px=len(subject),
            fog=round(w['fog_density'],6),ev=round(c['ev'],3),
            separation_rms=round(float(np.sqrt(np.mean(contrast**2))),2),
            field_sd=round(float(background.std()),2),
            dark_p05=round(float(np.percentile(contrast,5)),2),bright_p95=round(float(np.percentile(contrast,95)),2),
            highlights_pct=round(100*float((subject>=250).mean()),3),
            fps=round(t['stats']['delivery_fps'],2),held=read(p/'film.json')['held_slots'])

def run():
    with (ROOT/'Review/runway_arc.csv').open(encoding='utf-8-sig') as f:
        times={r['actor']:float(r['center_s']) for r in csv.DictReader(f) if r['kind']=='departure'}
    rows=[]
    for actor in ['B739','C172P']:
        for tag in [f'N4_rgb_runway{actor}',f'C5_vis0_{actor}',f'C5_vis1_{actor}']:
            folder=ROOT/tag
            if read(folder/'state.json',{}).get('stage')!='complete':continue
            for row in audit(folder/f'00_{actor}_departure',actor,times[actor]):
                rows.append(row)
                print(*row.values())
    if rows:export('daylight.csv',rows)
if __name__=='__main__':
    fleet=Fleet()
    run()
