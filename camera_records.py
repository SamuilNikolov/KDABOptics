"""Intrinsic and mounting records for native M6, M7 and R5 MP4s before montage.
Only measured settings and project coordinates. No image interpretation.
"""
from night_report import ROOT,OUT,read,write,export
from optics import lens_from_record,np
from sitegeo import origin,geoid,enu,llh
import json

def camera(t,cell):
    i,x,y,w,h=cell
    k=t['lenses'][f'cam{i}']
    lens=lens_from_record(dict(edge=t['edge'],cameras=t['lenses']),i,True)
    assert (lens.w,lens.h)==(w,h)
    assert np.allclose(lens.R@lens.R.T,np.eye(3),atol=1e-6)
    assert np.allclose(np.cross(lens.R[1],lens.R[0]),lens.R[2],atol=1e-6)
    lon,lat,height=llh(lens.eye)
    assert np.linalg.norm(enu(lon,lat,height)-lens.eye)<.0001
    yy,xx=np.mgrid[1:h-1:17,1:w-1:17]
    uv=np.column_stack((xx.ravel(),yy.ravel()))
    rays,valid=lens.rays(uv)
    actual,ok=lens.project(lens.eye+rays[valid])
    delta=np.linalg.norm(actual-uv[valid],axis=1)
    assert valid.sum()>500 and ok.all() and max(delta)<.01,(i,valid.sum(),max(delta))
    heading=float(np.degrees(np.arctan2(*lens.R[0,:2]))%360)
    pitch=float(np.degrees(np.arcsin(lens.R[0,2])))
    return dict(eye=i,video_x=x,video_y=y,width=w,height=h,
        model=['equidistant','rectilinear','equisolid','stereographic'][lens.model],
        fit=['circle','width','diagonal'][k['fit']],field_deg=k['fov'],
        focal_px=float(lens.f),principal_x_px=float(lens.center[0]),principal_y_px=float(lens.center[1]),
        k=k['k'],heading_deg=heading,elevation_deg=pitch,
        lon_deg=float(lon),lat_deg=float(lat),ellipsoid_m=float(height),
        approx_msl_m=float(height-geoid),enu_m=lens.eye.tolist(),forward=lens.R[0].tolist(),
        right=lens.R[1].tolist(),up=lens.R[2].tolist(),test_pixels=int(valid.sum()),
        max_reprojection_error_px=float(max(delta)))

def build():
    cases=[];rows=[]
    for prefix in ('M6_roof_','M7_gate_','R5_array'):
        for p in sorted(ROOT.glob(prefix+'*/0*/trial.json')):
            d=p.parent
            if read(d.parent/'state.json',{}).get('stage')!='complete':continue
            t=read(p);film=read(d/'film.json')
            if prefix=='R5_array':cells=read(d/'atlas.json')['cells']
            else:cells=[[0,0,0,t['edge'],t['lenses']['cam0']['height']]]
            assert [q[0] for q in cells]==film['camera_indices']
            assert all(x+w<=film['size'][0] and y+h<=film['size'][1] for i,x,y,w,h in cells)
            cams=[camera(t,cell) for cell in cells]
            folder='../'+d.relative_to(ROOT).as_posix()+'/'
            cases.append(dict(run=d.parent.name,video=folder+'Live.mp4',film=folder+'film.json',
                times=folder+'timestamps.csv',metadata=folder+'trial.json',cameras=cams))
            for c in cams:rows.append(dict(run=d.parent.name,**c))
    doc=dict(note='Simulation settings. No measured rooftop camera calibration. Full precision reproduces the model only.',
        origin_lon_lat_ellipsoid_m=origin,assumed_geoid_m=geoid,
        axes='East, north, up in metres. Heading clockwise from local north. Elevation positive upward.',
        convention='Integer pixel centers. Top left pixel is (0,0) in each active aperture. Add video_x and video_y for the matching source video pixel. Footer excluded.',
        projection='For angle t radians from forward, radius = focal_px times the radial law. Use positive right and negative up in the image plane.',
        radial_law=dict(equidistant='t * (1 + k0*t^2 + k1*t^4 + k2*t^6 + k3*t^8)',rectilinear='tan(t)',equisolid='2 sin(t/2)',stereographic='2 tan(t/2)'),
        timing='Use film.serials to join each video frame to timestamps.serial. Repeated values denote holds. Time in scene_s is synthetic.',
        tests='Pixel to ray and back on a 17 pixel grid, limited to the aperture. Numerical consistency only.',
        cases=cases)
    export('camera_records.csv',rows)
    write(OUT/'camera_records.json',json.dumps(doc,allow_nan=False,indent=2))
    print(len(cases),'videos',len(rows),'cameras',sum(r['test_pixels'] for r in rows),'rays',
          max(r['max_reprojection_error_px'] for r in rows),'max px')
if __name__=='__main__':build()
