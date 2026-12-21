"""Reachable rays and projected hull size for the KDAB six-camera array.
No terrain visibility or detections enter this geometric reference.
"""
from optics import axes,Lens,np,read_json,save_json
from fisheye_run import angles,out
from airframe_pose import animation,posed_hull
from flight import Fleet,HZ
from sitegeo import ROOT

def sky(half,pitch=12,e0=0,e1=90,segments=4000):
    # Uniform azimuth within the 30 degree symmetry cell, uniform solid angle.
    # Analytical fractions in azimuth for at least one, two or three cameras.
    e=np.deg2rad([e0,e1])
    z=np.sin(e[0])+(np.arange(segments)+.5)/segments*np.diff(np.sin(e))[0]
    p=np.deg2rad(pitch)
    d=(np.cos(np.deg2rad(half))-z*np.sin(p))/(np.sqrt(1-z*z)*np.cos(p))
    az=np.arccos(np.clip(d,-1,1))*180/np.pi
    return [float(np.clip((az-30*i)/30,0,1).mean()) for i in range(6)]

def rig():
    config=read_json('Data/rig.json')
    cams=config['cameras']
    assert [q['yaw'] for q in cams]==[0,60,120,180,240,300]
    assert all(q['pitch']==12 and not any(q['k']+q['offset_fru_m']) and q['size']==[2048,2048]
               and q['principal_px']==[1023.5,1023.5] for q in cams)
    return [Lens(config,q) for q in cams]

def hull_stats(fleet,key,lenses):
    # At one-second intervals use the projected vertices of every posed
    # section, including propeller and the gear deployment for this instant.
    states=fleet.tracks[key][::HZ]
    c=fleet.info[key]
    basis=np.stack([lens.R for lens in lenses])
    required=[];extent=[]
    for t,state in enumerate(states):
        pose=animation(key,c,t)
        pts=posed_hull(key,pose['gear'],pose['shaft_deg'])@axes(*state[3:])+state[:3]-lenses[0].eye
        rays=pts@basis.transpose(0,2,1)
        d=np.hypot(rays[:,:,1],rays[:,:,2])
        a=np.arctan2(d,rays[:,:,0])
        required.append(a.max(1))
        rect=rays[:,:,1:]*(a/np.maximum(d,1e-12))[:,:,None]
        extent.append(np.ptp(rect,axis=1).max(1))
    required=np.array(required);extent=np.array(extent)
    ev=c['events']
    t=np.arange(len(states))
    air=(t>ev['liftoff'])&(t<ev['touchdown'])
    return required,extent,air

def survey():
    fleet=Fleet()
    lenses=rig()
    ref={k:hull_stats(fleet,k,lenses) for k in fleet.info}
    result={}
    for fov in angles:
        cone=np.deg2rad(fov/2)
        focal=512/cone
        item=dict(sky=sky(fov/2),low_sky=sky(fov/2,e1=25),ground_band=sky(fov/2,e0=-4,e1=1),
                  focal_px=focal,center_px_per_deg=1024/fov,tracks={})
        totals={}
        for name,(required,extent,air) in ref.items():
            size=np.where(required<=cone,extent*focal,0.)
            rank=np.sort(size,axis=1)[:,::-1]
            item['tracks'][name]={}
            for mode,m in [('all',np.ones_like(air)),('aloft',air),('surface',~air)]:
                best=rank[m,0];pair=rank[m,1]
                row=dict(samples=int(m.sum()),one=int((best>0).sum()),two=int((pair>0).sum()),
                         one_6px=int((best>=6).sum()),two_6px=int((pair>=6).sum()),
                         two_12px=int((pair>=12).sum()),median_pair=float(np.median(pair)))
                item['tracks'][name][mode]=row
                bucket=totals.setdefault(mode,{})
                for key,n in row.items():
                    if key!='median_pair':bucket[key]=bucket.get(key,0)+n
        item.update(totals=totals)
        result[str(fov)]=item
        print(fov,np.round(item['sky'][:3],3),totals['aloft'])
    out.mkdir(exist_ok=True,parents=True)
    save_json(out/'geometry.json',result)
if __name__=='__main__':survey()
