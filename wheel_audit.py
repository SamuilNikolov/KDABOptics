"""Check every grounded replay sample against the actual terrain at low tire vertices."""
import numpy as np
from flight import Fleet,Ground,HZ,sample
from contact import load_mesh
from sitegeo import read_json,save_json

def measure(g,q,tire):
    f,r,h=tire.T
    hd,p,b=np.radians(q[:,3:].T)[:,:,None]
    above=h*np.cos(b)-r*np.sin(b)
    lateral=r*np.cos(b)+h*np.sin(b)
    forward=f*np.cos(p)-above*np.sin(p)
    up=f*np.sin(p)+above*np.cos(p)
    xy=np.stack([forward*np.sin(hd)+lateral*np.cos(hd),forward*np.cos(hd)-lateral*np.sin(hd)],axis=-1)
    return q[:,2,None]+up-g.z(xy+q[:,None,:2])

def audit():
    fleet=Fleet()
    g=Ground()
    gear=read_json('Data/gear.json')
    result={}
    for key,v in fleet.tracks.items():
        ev=fleet.info[key]['events']
        t=np.arange(len(v))/HZ
        rows=(t<=ev['liftoff'])|(t>=ev['touchdown'])
        stance=rows&((t<=ev['rotation'])|(t>=ev['touchdown']+3))
        tire=load_mesh(key)
        a=np.radians(gear[key]['static_pitch_deg'])
        z=tire[:,2]*np.cos(a)+tire[:,0]*np.sin(a)
        tire=np.unique(tire[z<=z.min()+.03],axis=0)
        front=tire[:,0]>.27*np.ptp(np.array(gear[key]['hull'])[:,0])
        stations=[front,~front&(tire[:,1]<0),~front&(tire[:,1]>0)]
        batches=[]
        for q in np.array_split(v[rows],1+int(rows.sum())//350):
            gap=measure(g,q,tire)
            batches.append(np.stack([gap[:,m].min(axis=1) for m in stations],axis=1))
        gaps=np.concatenate(batches)*1000.
        tri=gaps[stance[rows]]
        report=dict(samples=len(gaps),vertices=len(tire),lowest_mm=gaps.min(),
            max_nearest_mm=gaps.min(axis=1).max(),three_point_samples=len(tri),
            max_three_point_mm=tri.max(),lowest_local_s=t[rows][gaps.min(axis=1).argmin()])
        # Sweep moving poses between consecutive 25 Hz circuit samples.
        # This uses the Python reference interpolation, not GPU raster depths.
        sub=(t[:,None]+np.array([.25,.5,.75])/HZ).ravel()
        sub=sub[(sub<=ev['liftoff'])|(sub>=ev['touchdown'])]
        near=[]
        for times in np.array_split(sub,1+len(sub)//350):
            near.append(measure(g,sample(v,times),tire).min(axis=1))
        subgaps=np.concatenate(near)*1000.
        report.update(subframes=len(sub),subframe_min_mm=subgaps.min(),subframe_max_mm=subgaps.max(),
                      min_subframe_s=sub[subgaps.argmin()],max_subframe_s=sub[subgaps.argmax()])
        print(key,report,flush=True)
        result[key]=report
    save_json('Results/wheels.json',result)
    assert all(d['lowest_mm']>-.5 and d['max_nearest_mm']<6 and d['max_three_point_mm']<6 for d in result.values())
    assert all(d['subframe_min_mm']>-.5 and d['subframe_max_mm']<6 for d in result.values())
if __name__=='__main__':audit()
