"""Prove frame coverage against the original mesh, timestamp log and realized rays.
This bounds frustum clipping only. It does not test terrain occlusion or infer
any aircraft position from imagery. All values are synthetic scene projections.
"""
from passage_fit import ROOT,read,export,np,Fleet,envelope,directions,axes,lens_from_record
from rooftop_trials import passage_lenses
from functools import lru_cache
hull=lru_cache(maxsize=5)(envelope)

def assess(fleet,times,trial,index,prediction):
    actor=trial['actor']
    offset_yaw,offset_pitch,a,b=passage_lenses[actor]
    lens=lens_from_record(dict(edge=trial['edge'],cameras=trial['lenses']),index,True)
    if prediction:
        v=lens.R[0]
        h=np.degrees(np.arctan2(v[0],v[1]))
        p=np.degrees(np.arctan2(v[2],np.linalg.norm(v[:2])))
        lens.R=axes(h+offset_yaw,p+offset_pitch,0)
        lens.f=lens.w*.5/np.tan(np.radians((a,b)[index]*.5))
    else:
        assert lens.model==1 and abs(lens.spec['fov']-(a,b)[index])<.001
    raw=directions(fleet,actor,times,lens,hull(actor))
    rays=raw@lens.R.T
    assert np.min(rays[...,0])>0
    pixels=lens.center+lens.f*rays[...,1:]*[1,-1]/rays[...,:1]
    extent=np.array([lens.w,lens.h])
    gap=np.minimum(pixels+.5,extent-.5-pixels).min(axis=(1,2))
    width=np.ptp(pixels[...,0],axis=1)
    return dict(actor=actor,cam=index,edge=lens.w,hfov=(a,b)[index],samples=len(times),
                clipped=int((gap<0).sum()),min_margin_px=round(float(gap.min()),2),
                narrowest_px=round(float(width.min()),2),widest_px=round(float(width.max()),2))

def run():
    fleet=Fleet()
    rows=[]
    for path in [ROOT/'T2_light1_2350',*sorted(ROOT.glob('P3_full*')),*sorted(ROOT.glob('P4_pair*'))]:
        if not path.is_dir():continue
        if read(path/'state.json').get('stage')!='complete':continue
        prediction=path.name.startswith('T2')
        for item in sorted(path.glob('*_outbound')):
            data=read(item/'trial.json')
            if not data:continue
            actor=data['actor']
            if prediction:
                mid=fleet.event(actor,'liftoff')+(14.2 if actor in ('B739','A320neo') else 14.)
                times=mid+np.linspace(-3.15,3.15,379)
                slots=0
            else:
                log=np.genfromtxt(item/'timestamps.csv',delimiter=',',names=True)
                film=read(item/'film.json')
                assert set(film['serials'])<=set(log['serial'])
                slots=film['held_slots']
                times=log['scene_s']
            for i in range(len(data['lenses'])):
                r=assess(fleet,times,data,i,prediction)
                row=dict(source='predicted' if prediction else path.name,**r,
                         delivery_fps='' if prediction else round(data['stats']['delivery_fps'],2),
                         held_slots='' if prediction else slots)
                rows.append(row)
                print(*row.values())
    export('passage_check.csv',rows)
    assert len([r for r in rows if r['source']=='predicted'])==10
    assert all(r['clipped']==0 for r in rows)
if __name__=='__main__':run()
