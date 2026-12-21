"""Plan locked MicaPlex views through the full rotation or touchdown.
Angles are fixed before UE starts. Intersect no synthetic trajectory with imagery.
"""
from passage_fit import ROOT,read,export,envelope,centre_angles,axes,lens_from_record,Fleet,np
import math

actors=('B739','A320neo','DA42','C172P','DA62')
duration=18
def framing(fleet,actor,verts,views,kind):
    center=fleet.event(actor,'liftoff' if kind=='departure' else 'touchdown')+(-3. if kind=='departure' else 3.)
    if center<duration*.5+.6:center+=fleet.info[actor]['period']
    times=center+np.linspace(-9.2,9.2,737)
    state=fleet.at(times)[actor]
    mats=np.stack([axes(*s[3:]) for s in state])
    # Derive a coarse field from the support hull, then verify all temporal
    # samples for each lens. Chunk to bound working memory on the capture PC.
    samples=np.arange(0,len(times),8)
    rays=verts@mats[samples]+state[samples,None,:3]-views[0].eye
    front=rays.mean(axis=(0,1))
    h=np.degrees(np.arctan2(front[0],front[1]))
    p=np.degrees(np.arctan2(front[2],np.linalg.norm(front[:2])))
    class Anchor: R=axes(h,p,0)
    _,rotation=centre_angles(rays,Anchor)
    d=rotation[0]
    head=(np.degrees(np.arctan2(d[0],d[1]))-258.128+180)%360-180
    pitch=np.degrees(np.arctan2(d[2],np.linalg.norm(d[:2])))
    result=dict(actor=actor,kind=kind,center_s=round(center,6),yaw=round(float(head),5),pitch=round(float(pitch),5))
    for i,view in enumerate(views):
        limits=[];widths=[]
        for j in range(0,len(times),32):
            local=verts@mats[j:j+32]+state[j:j+32,None,:3]-view.eye
            rays=local@rotation.T
            assert rays[...,0].min()>0
            relative=rays[...,1:]/rays[...,:1]
            limits.append((abs(relative)*[1.,16/9]).max())
            widths.extend(np.ptp(relative[...,0],axis=1))
        if i==0:
            narrow=max(4.5,.5*math.ceil(4*np.degrees(np.arctan(max(limits)/.899))))
            wide=max(20.,2*narrow)
            result.update(primary=narrow,context=wide)
        width=(narrow,wide)[i]
        assert width<80
        angle=np.tan(np.radians(width*.5))
        margin=.5*(1.-max(limits)/angle)
        assert margin>.05
        result.update({f'margin{i}_pct':round(float(100*margin),2),
            f'min{i}_px_at1280':round(float(640*min(widths)/angle),2),
            f'max{i}_px_at1280':round(float(640*max(widths)/angle),2)})
    return result

if __name__=='__main__':
    meta=read(ROOT/'G3_grain2_1500/00_B739_rotate/trial.json')
    fleet=Fleet()
    views=[lens_from_record(dict(edge=meta['edge'],cameras=meta['lenses']),i,True) for i in (0,1)]
    data=[]
    for actor in actors:
        vertices=envelope(actor)
        for key in ('departure','landing'):
            row=framing(fleet,actor,vertices,views,key)
            print(*row.values(),flush=True)
            data.append(row)
    export('runway_arc.csv',data)
