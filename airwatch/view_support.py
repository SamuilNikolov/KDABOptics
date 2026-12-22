"""Visual-only cross-checks for simultaneous, co-located wide and detail pinholes."""
from math import dist,hypot,isclose,isfinite
from collections import Counter


def candidates(frame,lens):
    if lens.model!=1 or not isfinite(lens.f) or lens.f<=0:
        raise ValueError('positive pinhole focal length required')
    rays = {}
    for o in frame['observations']:
        k = o['track']
        ray = o['ray_enu']
        w,h = o['width_px'],o['height_px']
        x,y = o['center_px']
        if (k is None or k in rays or len(ray)!=3 or not isclose(hypot(*ray),1.,abs_tol=1e-6)
                or o['model']!=o['visual_model'] or min(w,h)<=0 or
                not all(map(isfinite,(x,y,w,h))) or not dist(o['eye_enu'],lens.eye)<=1.e-6):
            raise ValueError('invalid visual observation')
        inside = (.55*w<=min(x,lens.w-1-x) and .55*h<=min(y,lens.h-1-y))
        rays[k] = (ray,w/lens.f,o['visual_model'],inside)
    return rays


def support(wide,detail,lens,zoom):
    """Return publication proposals per wide track. Skip ambiguous links on either side."""
    if (wide['frame']!=detail['frame'] or wide['t']!=detail['t'] or not isfinite(wide['t'])
            or not dist(lens.eye,zoom.eye)<=1.e-6):
        raise ValueError('need co-located views at one exposure')
    a,b = candidates(wide,lens),candidates(detail,zoom)
    pairs = [(i,j) for i,(u,w,_,_) in a.items() for j,(v,z,_,inside) in b.items()
             if inside and .6<=z/w<=1/.6 and dist(u,v)<=.20*min(w,z)]
    left,right = (Counter(pair[k] for pair in pairs) for k in (0,1))
    links = {i:j for i,j in pairs if left[i]==right[j]==1}
    out = {}
    for i,(ray,_,label,_) in a.items():
        j = links.get(i)
        extra = b[j][2] if j is not None else None
        direction = ray
        if j is not None:
            vector = [x+y for x,y in zip(ray,b[j][0],strict=True)]
            norm = hypot(*vector)
            if norm<1e-6:
                raise ValueError('opposite rays')
            direction = [x/norm for x in vector]
        conflict = bool(label and extra and label!=extra)
        out[i] = dict(link=j,ray=direction,raw=label,
                      veto=None if conflict else label,
                      confirm=label if label==extra else None,
                      fill=None if conflict else label or extra)
    return out
