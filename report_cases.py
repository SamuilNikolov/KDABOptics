"""Create file-only WGS84 reports independently of rendered aircraft and detections."""
from sitegeo import np,ROOT,llh,save_json
from sequence import frames
import math,zlib
folder=ROOT/'Results/Integrity'
def build():
    folder.mkdir(exist_ok=True)
    source=[dict(meta,png_crc32=zlib.crc32(path.read_bytes())) for meta,path in frames()]
    if len(source)<24:raise ValueError("need at least 24 frames")
    times=np.asarray([m['time_s'] for m in source])
    if np.any(np.diff(times)<=0):raise ValueError("non-increasing capture")
    start=times[18]
    name='A320neo'
    reference=[]
    calibration=[]
    for meta in source:
        t=meta['time_s']
        reference.append({key:dict(t=t,lon=q['llh'][0],lat=q['llh'][1],h=q['llh'][2]) for key,q in meta['aircraft'].items()})
        calibration.append({key:meta[key] for key in ('frame','time_s','edge','cameras','png_crc32')})
    save_json(folder/'cameras.json',calibration)
    save_json(folder/'nominal.json',reference)
    cases=['nominal','step','drift','rotating','diverging','radial','delayed','lost_report']
    for case in cases[1:]:
        rows=[]
        for i,m in enumerate(source):
            t=times[i];dt=t-start
            if dt<0:rows.append(reference[i]);continue
            rec=dict(reference[i])
            point=np.array(m['aircraft'][name]['enu'])
            distance=point-np.asarray(m['cameras']['cam0']['enu'])
            if case=='lost_report':
                rec.pop(name)
                rows.append(rec)
                continue
            if case=='step':offset=[40,0,0]
            if case=='drift':offset=[20*dt,0,0]
            if case=='rotating':offset=[40*math.cos(2*dt),40*math.sin(2*dt),0]
            if case=='diverging':offset=[0,10*dt*dt,0]
            if case=='radial':offset=40*distance/np.linalg.norm(distance)
            if case=='delayed':offset=np.asarray(source[i-4]['aircraft'][name]['enu'])-point
            lon,lat,h=llh(point+offset)
            rec[name]=dict(t=t,lon=lon,lat=lat,h=h)
            rows.append(rec)
        save_json(folder/f'{case}.json',rows)
    save_json(folder/'experiment.json',dict(target=name,start_s=start,cases=cases,ids=sorted(reference[0]),
        step_east_m=40,drift_east_mps=20,rotating_radius_m=40,rotating_radps=2,
        diverging_north_mps2=20,radial_away_m=40,delayed_frames=4))
if __name__=='__main__':build()
