"""Regression checks, generated track contact envelopes and visual airfield alignment."""
from flight import *
from PIL import Image, ImageDraw
from runway_view import rectified
def audit():
    f=Fleet();g=Ground()
    summary={}
    # Check the full joint period. Point separations are diagnostic only.
    dt=.1
    pts=f.at(np.arange(0,4800,dt))
    distances={}
    for k,j in itertools.combinations(pts,2):
        dist=np.linalg.norm(pts[k][:,:3]-pts[j][:,:3],axis=1)
        distances[k+' '+j]=dict(m=float(dist.min()),time_s=float(dist.argmin()*dt))
    print('Pairwise minima',distances)
    summary['min_separation']=distances
    board=Image.new('RGB',(1700,520),(10,20,29))
    for i,rw in enumerate(['07L','07R']):
        scale=[2.,.66][i];w=int(1700*scale)
        lo=[-70,-60][i]
        im=rectified(rw,lo,lo+w,-int(scale*195),int(scale*60),scale)
        draw=ImageDraw.Draw(im,'RGBA')
        p,v,r,L=runway_frame(rw)
        for key,a in f.tracks.items():
            if f.info[key]['runway']!=rw:continue
            ev=f.info[key]['events']
            t=np.arange(len(a))/HZ
            ground=(t<ev['liftoff'])|(t>ev['touchdown'])
            taxi=t>ev['exit']
            xy=(a[:,:2]-p)@np.stack([v,r],axis=1)
            pixels=(xy- [lo,-int(scale*195)])/scale
            for mask,color in [(taxi,'#29f9d0'),(ground&~taxi,'#fabe49')]:
                for part in np.split(np.flatnonzero(mask),np.where(np.diff(np.flatnonzero(mask))>1)[0]+1):
                    draw.line([tuple(x) for x in pixels[part]],fill=color,width=2)
            for evt,col in [('liftoff','#ffe98b'),('touchdown','#ffffff')]:
                u,z=pixels[int(ev[evt]*HZ)]
                draw.ellipse((u-4,z-4,u+4,z+4),fill=col)
            gear=Gear(key,g)
            def min_gap(q):
                ff,rr,hh=gear.hull.T
                heading,pitch,roll=np.radians(q[:,3:].T)[:,:,None]
                x=hh*c(roll)-rr*s(roll)
                lateral=rr*c(roll)+hh*s(roll)
                forward=ff*c(pitch)-x*s(pitch)
                up=ff*s(pitch)+x*c(pitch)
                loc=np.stack([forward*s(heading)+lateral*c(heading),forward*c(heading)-lateral*s(heading)],axis=-1)
                return (q[:,2,None]+up-g.z(loc+q[:,None,:2])).min(axis=1)
            samples=np.r_[np.arange(0,ev['liftoff']+3,.11),np.arange(ev['touchdown']-3,ev['exit'],.13),np.arange(ev['exit'],f.info[key]['period'],.55)]
            q=sample(a,samples)
            gap=np.concatenate([min_gap(batch) for batch in np.array_split(q,1+len(q)//400)])
            taxi_mask=(samples<ev['liftoff'])|(samples>ev['touchdown'])
            vxy=(np.roll(a[:,:2],-1,0)-np.roll(a[:,:2],1,0))*HZ*.5
            angle=(np.degrees(np.arctan2(vxy[:,0],vxy[:,1]))-a[:,3]+180)%360-180
            stats=dict(checked=len(q),min_gap_mm=float(gap.min()*1000),max_gap_ground_mm=float(gap[taxi_mask].max()*1000),
                       worst_heading_deg=float(abs(angle).max()),grounded_samples=int(ground.sum()),
                       lowest_at_s=float(samples[np.argmin(gap)]))
            print(key,stats)
            summary[key]=stats
        board.paste(im,(0,260*i))
    board.save(ROOT/'Results/Taxi.png')
    save_json('Results/flight_checks.json',summary)
    assert min(d['m'] for d in distances.values())>60
    for key in f.tracks:
        d=summary[key]
        assert d['min_gap_mm']>-.5 and d['max_gap_ground_mm']<6 and d['worst_heading_deg']<.02
        assert f.info[key]['max_accel_mps2']<3
    return summary
if __name__=='__main__':audit()
