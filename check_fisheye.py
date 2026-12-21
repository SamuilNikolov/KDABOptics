"""Independent ring check using dense unit vectors and inverse projection."""
import argparse,math
from fisheye_layout import angles,limits,optimal,commands
from fisheye_geometry import rig,sky
from fisheye_run import out
from optics import Lens,axes
from sitegeo import read_json,np,save_json
import bridge

def verify():
    assert angles('135')==(135.,)*6
    assert angles('90,120,150,180,190,220')==(90.,120.,150.,180.,190.,220.)
    for text in ('NaN','inf','0','29.99','240.01','90,120','170,','  ','125,125,125,125,125,125,125'):
        try:angles(text)
        except argparse.ArgumentTypeError:continue
        raise AssertionError(text)
    series=list(commands(angles('135'),25,0))
    assert len(series)==12
    for msg in series:bridge.validate(*msg)
    cfg=read_json('Data/rig.json')
    headings=np.arange(0,360,60)
    checks=[]
    for lower in [0,-4]:
        for rank in [1,2,3]:
            p,f=optimal(lower,rank)
            assert abs(limits(p,lower,rank)[0]-limits(p,lower,rank)[1])<1.e-8
            for move in np.arange(0,90.1,.1):
                assert 2*max(limits(float(move),lower,rank))>=f-1.e-8
            checks.append(dict(rank=rank,floor_deg=lower,pitch=p,fov_deg=f))
    table=[]
    for field,pitch in [(90,12),(120,12),(150,12),(160,12),(180,12),(190,12),(220,12),(135,25)]:
        cameras=[Lens(cfg,dict(cam,fov=field,pitch=pitch)) for cam in cfg['cameras']]
        axis=np.stack([q.R[0] for q in cameras])
        ideal=np.asarray([axes(h+cfg['heading_deg'],pitch)[0] for h in headings])
        assert abs(ideal-axis).max()<1.e-8
        # Uniform sky samples at midpoints, independent of the analytic integration.
        az=2*np.pi*(np.arange(1800)+.5)/1800
        z=(np.arange(800)+.5)/800
        counts=np.zeros(7,int)
        for zz in np.array_split(z,40):
            r=np.sqrt(1-zz**2)
            rays=np.stack([np.outer(r,np.sin(az)),np.outer(r,np.cos(az)),np.broadcast_to(zz[:,None],(len(zz),len(az)))],2)
            n=((rays@axis.T)>=math.cos(math.radians(field*.5))).sum(2)
            counts+=np.bincount(n.ravel(),minlength=7)
        ratio=np.cumsum(counts[::-1])[::-1][1:]/counts.sum()
        analytical=sky(field/2,pitch=pitch)
        assert abs(ratio-analytical).max()<.001
        # Realized sensor model on a continuous set of high and near-horizon directions.
        a,b=np.meshgrid(np.arange(360)+cfg['heading_deg'],np.r_[-4,np.arange(0,91)])
        a,b=np.radians([a,b])
        direction=np.stack([np.sin(a)*np.cos(b),np.cos(a)*np.cos(b),np.sin(b)],2)
        n=np.zeros(a.shape,int)
        maxerr=0.
        for lens in cameras:
            uv,visible=lens.project(lens.eye+direction*500)
            back,_=lens.rays(uv[visible])
            maxerr=max(maxerr,float(np.linalg.norm(direction[visible]-back,axis=1).max()))
            n+=visible
        assert maxerr<1.e-11
        if pitch==25:assert n.min()>=2
        table.append(dict(fov=field,pitch=pitch,overlap=ratio.tolist(),worst_count=int(n.min()),ray_error=maxerr))
        print(field,pitch,n.min(),np.round(ratio[:3],4))
    save_json(out/'geometry_validation.json',dict(bounds=checks,rows=table))
if __name__=='__main__':verify()
