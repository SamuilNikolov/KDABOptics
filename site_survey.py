"""Independent elevated checks of the local airport and surrounding city in Unreal."""
from sitegeo import ROOT,llh,save_json
from runway_views import snap,credited,attribution,setup_subject
from types import SimpleNamespace
import bridge,numpy as np,time

def pose(eye,heading,pitch,stamp):
    lon,lat,h=llh(eye).tolist()
    items=[dict(kind='rig',id='rig',lon=lon,lat=lat,h=h,heading=0,pitch=0,roll=0)]
    for i in range(6):
        items.append(dict(kind='camera',id=f'cam{i}',heading=heading,pitch=pitch,roll=0,
                          forward=0,right=0,up=0))
    return dict(t=stamp,items=items)

def light_check(sub,args,w,out,deadline):
    # Use exactly the live viewer controls and fixed viewpoint for every pass.
    bridge.limits['fov']=(4,240)
    w.subject_fields=(8,24)
    t=setup_subject(SimpleNamespace(subject='B739',mast=6.,radius=.12))
    info={}
    for i in range(6):
        bridge.hub.push('response',f'cam{i}',dict(t=time.time(),sigma_center_px=.35,sigma_rim_px=.76,falloff_ev=.63,fringe_px=.3))
    for label,params in [('Morning',dict(preset='scattered',hour=12.75,coverage=.57,fog_density=.011,sky_factor=1.65)),
                         ('Shower',dict(preset='rain',hour=17.25,fog_density=.029,rain=.46)),
                         ('LateSun',dict(preset='scattered',hour=23.15,coverage=.58,fog_density=.009,sky_factor=1.7))]:
        stamp=w.submit(w.config(**params))
        stable=0
        while True:
            frame=sub.read(30)
            m=frame.meta
            if m['rejected']:raise ValueError('weather or lens rejected')
            if time.monotonic()>deadline:raise TimeoutError((label,m.get('google_progress')))
            ok=m['settled'] and abs(m['weather']['t']-stamp)<.001 and abs(m['time_s']-t)<.001 and m['cameras']['cam0']['fov']==8
            if args.hybrid:ok=ok and m.get('hybrid_ready') and m.get('google_progress',0)>=99.99
            stable=stable+1 if ok else 0
            if stable>=9:break
        edge=args.edge
        dx=int(edge*.431);dy=int(dx*9/16);s=edge//2
        for index,slot in enumerate(('Detail','Context')):
            x=s+index*edge
            snap(out/f'{label}_{slot}.png',credited(frame.bgr[s-dy:s+dy,x-dx:x+dx],m))
        info[label]=dict(subject='B739',seconds=t,camera=m['cameras']['cam0'],weather=m['weather'],
                         controls=params,credits=attribution(m),progress=m.get('google_progress'),meshes=m.get('google_meshes'))
        save_json(out/'Lighting.json',info)
        print(label,m.get('google_meshes'),flush=True)
    w.subject_fields=None

def capture(sub,args):
    import weather_studio as w
    out=ROOT/'Results'/'Hybrid'/('Survey' if args.hybrid else 'OfflineSurvey')
    out.mkdir(parents=True,exist_ok=True)
    report={}
    deadline=time.monotonic()+args.seconds-10
    if args.light_check:light_check(sub,args,w,out,deadline)
    for label,eye,az,el,fov in [('Airport',[-220,110,1675],0,-90,135),
                                 ('Approach',[1580,390,255],251,-14,90)]:
        weather=w.options(args)
        weather['field']=fov
        stamp=w.submit(w.config(**weather))
        bridge.hub.push('poses','scene',pose(eye,az,el,stamp))
        bridge.hub.push('replay','fleet',dict(t=stamp,seconds=474.35,rate=0))
        start=time.monotonic()
        stable=0
        while True:
            frame=sub.read(30)
            m=frame.meta
            if m['rejected']:raise ValueError('pose or lens rejected')
            c=m['cameras']['cam0']
            error=float(np.linalg.norm(np.array(c['enu'])-eye))
            if time.monotonic()>deadline:raise TimeoutError((label,error,m.get('google_progress'),c['forward']))
            ok=m['settled'] and abs(m['seek_stamp']-stamp)<.001 and error<.02 and abs(c['fov']-fov)<.001
            if args.hybrid:ok=ok and m.get('hybrid_ready') and m.get('google_progress',0)>=99.99
            stable=stable+1 if ok else 0
            if stable>=24 and time.monotonic()-start>=8:break
        snap(out/f'{label}.png',credited(frame.bgr[:args.edge,:args.edge],m))
        report[label]=dict(commanded_enu=eye,position_error_m=error,heading=az,pitch=el,
                           camera=c,credits=attribution(m),weather=m['weather'],progress=m.get('google_progress'),
                           meshes=m.get('google_meshes'))
        save_json(out/'Survey.json',report)
        print(label,error,m.get('google_meshes'),flush=True)
