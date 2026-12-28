"""Compare fixed and local wheel segmentation on cached detector crops.

Each row supplied to evaluate is (video_seconds, gray_region, wheel_box,
optional_hand_pair). Crops and manual reference labels are not distributed.
Only detection coverage, rough label agreement and motion sensitivity
are reported. Fixed detector outputs are reused under every transform.
"""
import numpy as np

from .axle_range import tire_centres, far_station


def variants(image):
    values = np.arange(256,dtype=float)
    yield 'source', image
    for name,lut in [('dim',.42*values),('lift',255*(values/255)**.55),
                     ('veil',.52*values+106.),('flat',.08*values+145.)]:
        yield name, np.rint(lut).astype(np.uint8)[image]
    yield 'gradient', np.rint(image*np.linspace(.3,1.,image.shape[1])).astype(np.uint8)


def sky_centres(image,box):
    """Normalize a linear horizontal brightness ramp below the aircraft.

    This assumes visible sky below the gear. A cluttered reference strip
    cancels the measurement. It must not be used for touchdown imagery.
    """
    x0,y0,x1,y1 = np.rint(box).astype(int)
    width=x1-x0
    high,low=y1-int(.08*width),y1+int(.06*width)
    if (width<70 or y0>=y1 or x0<0 or x1>image.shape[1] or high<0 or low>len(image)
            or image.ndim!=2 or image.dtype!=np.uint8):
        return None
    roi=image[high:low,x0:x1]
    band=roi[-max(3,int(.018*width)):]
    profile=band.mean(axis=0)
    x=np.linspace(-1.,1.,width)
    background=profile.mean()+x*np.dot(x,profile)/np.dot(x,x)
    if background.min()<24 or np.mean((profile-background)**2)>100.:
        return None
    norm=np.clip(roi*(150./background).astype(np.float32),0,255).astype(np.uint8)
    result=tire_centres(norm,(0,0,width,y1-high),threshold=None)
    if result is None:
        return None
    a,b,y=result
    return x0+a,x0+b,high+y


def evaluate(frames,track,focal,offset,station):
    """Fit after measuring every frame. No archive data or timestamps in UTC."""
    observations={}
    for t,im,box,ref in frames:
        for name,image in variants(im):
            for method,measure in [('fixed',tire_centres),('local',local_centres),('sky',sky_centres)]:
                hit=measure(image,box)
                x0,y0,x1,y1 = box
                # The same detector region moved above the wheel bases.
                dy=round(.14*(x1-x0))
                control=measure(image,(x0,y0-dy,x1,y1-dy))
                observations.setdefault((name,method),[]).append((t,hit,ref,control))
    for (name,method),rows in observations.items():
        hits = [(time,b-a) for time,hit,_,_ in rows if hit is not None for a,b,_ in [hit]]
        matched = [max(abs(r[0]-h[0]),abs(r[1]-h[1]))
                   for _,h,r,_ in rows if h is not None and r is not None]
        result = dict(variant=name,method=method,frames=len(rows),detected=len(hits),
                      hand_labels=sum(r is not None for _,_,r,_ in rows),
                      hand_detected=len(matched),hand_both_within_3px=sum(e<=3 for e in matched),
                      upper_pairs=sum(c is not None for _,_,_,c in rows))
        velocity = rms = None
        if len(hits)>=30:
            t,width=map(np.array,zip(*hits,strict=True))
            if np.ptp(t)>=10.:
                try:
                    x=far_station(width,track,focal,offset,station)
                except ValueError:
                    pass
                else:
                    v,b=np.polyfit(t,x,1)
                    velocity=round(float(v*3600/1852),3)
                    rms=round(float(np.mean((x-v*t-b)**2)**.5),3)
        yield dict(**result,estimated_kt=velocity,scatter_m=rms)


def local_centres(image,box):
    return tire_centres(image,box,threshold=None)
