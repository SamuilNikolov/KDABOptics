"""Compare cadence and detail on identical aircraft and lenses in two-view flight runs.
Detail records two native sensor frames per pass. Source poses place the bounds.
These gradients are sensitive to aliasing and noise as well as detail.
"""
from film_detail import lens_of,Fleet,model,axes,ROOT,read,export,np,cv2
from pathlib import Path

def edge_metrics(path,trial,fleet,i):
    cam=lens_of(trial,i)
    actor=trial['actor']
    times=np.genfromtxt(path/'timestamps.csv',names=True,delimiter=',')['scene_s']
    measures=[]
    for stamp,t in zip(['Start','End'],times[[0,-1]]):
        pose=fleet.at(float(t))[actor]
        world=pose[:3]+model(actor)[0]@axes(*pose[3:])
        uv,ok=cam.project(world)
        assert ok.all()
        file=path/(stamp+('Context' if i else '')+'.png')
        offset=0 if i else (cam.w-cam.h)//2
        img=cv2.imdecode(np.fromfile(file,np.uint8),0)[offset:offset+cam.h,:cam.w]
        assert img.shape==(cam.h,cam.w)
        low=np.floor(uv.min(axis=0)).astype(int)-4
        high=np.ceil(uv.max(axis=0)).astype(int)+5
        assert (low>=0).all() and (high<=[cam.w,cam.h]).all()
        chip=img[low[1]:high[1],low[0]:high[0]].astype('f')
        d=chip-cv2.GaussianBlur(chip,(9,9),1.25)
        rms=chip.std()
        measures.append((np.ptp(uv[:,0]),rms,d.std(),d.std()/max(1,rms)))
    return np.mean(measures,axis=0)

def summarize():
    rows=[]
    fleet=Fleet()
    for p in sorted(ROOT.glob('P4_pair*')):
        if read(p/'state.json',{}).get('stage')!='complete':continue
        cases=[]
        for path in sorted(p.glob('*_outbound')):
            meta=read(path/'trial.json')
            film=read(path/'film.json')
            s=meta['stats']
            assert abs(s['wall_speed']-1)<.02 and film['camera_indices']==[0,1]
            assert film['held_slots']==(np.diff(film['serials'])==0).sum()
            cases.append((s,film))
            for i in [0,1]:
                c=meta['lenses']['cam'+str(i)]
                width,rms,fine,ratio=edge_metrics(path,meta,fleet,i)
                rows.append(dict(run=p.name,actor=meta['actor'],eye=i,width=meta['edge'],hfov=c['fov'],
                    moving_width=c.get('moving_samples_across',meta['cube']),exposure_ms=meta['shutter_ms'],samples=meta['shutter_samples'],
                    mean_span_px=round(width,2),rms=round(rms,3),fine_rms=round(fine,3),fine_ratio=round(ratio,4),
                    fps=round(s['delivery_fps'],2),age95_ms=round(s['p95_age_ms'],1),slots=film['frames'],held=film['held_slots']))
        assert len(cases)==5
        mean=np.mean([s['delivery_fps'] for s,f in cases])
        count=sum(f['frames'] for s,f in cases)
        held=sum(f['held_slots'] for s,f in cases)
        print(p.name,round(mean,2),held,count,[round(float(np.median([r['fine_ratio'] for r in rows
               if r['eye']==i and r['run']==p.name])),4) for i in [0,1]])
    if rows:export('pair_quality.csv',rows)

if __name__=='__main__':summarize()
