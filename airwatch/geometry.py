"""Metric hypotheses from independently measured pixels. No feed access."""
import numpy as np

from sitegeo import geoid, llh, runways
from .recordings import MODELS, SPAN


def direction(ray):
    x,y,z = ray
    return (float(np.degrees(np.arctan2(x,y))%360),
            float(np.degrees(np.arctan2(z,np.hypot(x,y)))))


def unit(vec):
    return vec/np.maximum(1e-12,np.linalg.norm(vec,axis=-1,keepdims=True))


def intersections(eye, rays, key):
    """Conditional ranges on a specified horizontal centerline, including its short extension."""
    start, axis, length = runways[key]
    side = np.array([-axis[1],axis[0]])
    sine = rays[:,:2]@side
    d = np.divide((start-eye)[:2]@side,sine,out=np.full(len(sine),np.nan),where=abs(sine)>=.05)
    station = ((eye-start)[:2]+rays[:,:2]*d[:,None])@axis[:2]
    valid = (d>=80)&(d<=8000)&(station>=-1800)&(station<=length+1800)
    return np.where(valid,d,np.nan)


def intersection(eye,ray,key):
    d = intersections(eye,np.asarray(ray)[None,:],key)[0]
    return float(d) if np.isfinite(d) else None


def incompatible(model_index,span):
    """Use geometry only to veto. Never substitute the closest class as the answer."""
    if not .75<=span/SPAN[model_index]<=1.25:
        return True
    if model_index in (1,2):
        # The two twins differ by just 1.05 m. Suppress if the span favours the
        # other twin by more than a quarter of the separation between them.
        return abs(span-SPAN[model_index])-abs(span-SPAN[3-model_index])>.25*(SPAN[2]-SPAN[1])
    return False


def triangulate(eyes, rays, sigma_degrees=.05):
    """Only use simultaneous, independently surveyed and well-separated cameras."""
    origins = np.asarray(eyes,float)
    rays = unit(np.asarray(rays,float))
    if origins.shape!=rays.shape or rays.ndim!=2 or rays.shape[1]!=3 or len(rays)<2:
        raise ValueError('equal sets of at least two xyz origins and rays required')
    if not np.isfinite([origins,rays]).all() or (np.linalg.norm(rays,axis=1)<.99).any():
        raise ValueError('invalid ray')
    if not 0<sigma_degrees<5:
        raise ValueError('invalid angular uncertainty')
    parallax = np.degrees(np.arccos(np.clip(np.min(abs(rays@rays.T)),0.,1.)))
    if parallax<max(1.,10*sigma_degrees):
        return None
    proj = np.eye(3)-rays[:,:,None]*rays[:,None,:]
    xyz = np.linalg.solve(proj.sum(0),np.einsum('ijk,ik->j',proj,origins))
    errors = np.degrees(np.arccos(np.clip((unit(xyz-origins)*rays).sum(1),-1,1)))
    if max(errors)>3*sigma_degrees:
        return None
    return xyz


def fit(times, series):
    # Robust causal linear fit, referenced to newest sample. Downweight individual outliers.
    A = np.column_stack((np.ones(len(times)),times-times[-1]))
    coef = np.linalg.lstsq(A,series,rcond=None)[0]
    res = np.linalg.norm(series-A@coef,axis=1)
    w = np.minimum(1.,max(1e-6,1.8*np.median(res))/np.maximum(res,1e-8))[:,None]
    return np.linalg.lstsq(A*w,series*w,rcond=None)[0]


def accept_outline(result,track_length,width,margin=.18):
    if result is None or result[1]<4 or track_length<5 or width<60:
        return False
    scores = result[0]
    best = float(scores.max())
    return bool(best>=.39 and best-np.partition(scores,-2)[-2]>=margin)


def describe(track, lens, runway=None, threshold=.68, *, shape_only=False, shape_result=None,gate_scale=1.,
             retain=None,sustain=None):
    times = np.array([t for t,_ in track.history])
    boxes = [b for _,b in track.history]
    scores = track.distribution() if not shape_only else (
        np.zeros(len(MODELS)) if shape_result is None else shape_result[0])
    top = int(scores.argmax())
    best = float(scores[top])
    last = boxes[-1]
    recent = times>=times[-1]-.22
    anchors = np.stack([b.anchor for b in boxes])
    pixels = fit(times[recent],anchors[recent])[0]
    ray, ok = lens.rays(pixels)
    if not ok or np.any(pixels<0) or np.any(pixels>=[lens.w,lens.h]):
        return None
    az,el = direction(ray)
    decision_width = last.width*gate_scale
    mature = len(times)>=5 and decision_width>=60
    confirmed = best>=threshold and mature
    # The two jet meshes share the same nominal span. Their individual identities
    # can be uncertain while a shared-scale estimate is still available.
    shared = mature and float(scores[3:].sum())>=.85
    if shape_only:
        # No appearance-based fallback when the silhouette is weak.
        mature = mature and shape_result is not None and shape_result[1]>=4
        confirmed = accept_outline(shape_result,len(times),decision_width)
        retained = (not confirmed and retain==MODELS[top] and
                    accept_outline(shape_result,len(times),decision_width,.10))
        sustained = (not confirmed and not retained and sustain==MODELS[top] and
                     accept_outline(shape_result,len(times),decision_width,.10))
        confirmed = confirmed or retained or sustained
        shared = mature and top>=3 and scores[3:].sum()>=.75 and scores[:3].max()<.25
    family = ('narrowbody_jet' if top>=3 else 'light_twin' if top else 'light_single')
    shape_model = MODELS[top] if confirmed else None
    measured = None
    if runway or confirmed or shared:
        widths = np.array([b.width for b in boxes])
    if runway:
        rays = lens.rays(anchors)[0]
        along = intersections(lens.eye,rays,runway)
        good = (times>=times[-1]-.8)&np.isfinite(along)
        if shape_only and mature and good.sum()>=4 and good[-1]:
            measured = float(np.median(along[good]*widths[good]/lens.f))
            if confirmed and incompatible(top,measured):
                confirmed = False
            # Wrong-size hypotheses cannot generate a position or a replacement label.
            shared = shared and not incompatible(3,measured)
    data = dict(track=track.ident, model=MODELS[top] if confirmed else None,
                visual_model=shape_model,conditional_span_m=measured,
                family=family if confirmed or shared else None,
                candidate=MODELS[top] if not shape_only or shape_result is not None else None,
                type_method='silhouette' if shape_only else 'cnn',
                score=best, model_scores=dict(zip(MODELS,scores.tolist())),
                center_px=last.center.tolist(), anchor_px=pixels.tolist(),
                width_px=float(last.width),height_px=float(last.height),
                azimuth_deg=az,elevation_deg=el,ray_enu=ray.tolist(),eye_enu=lens.eye.tolist(),
                status='bearing_only', metric=None, attitude=None)
    if shape_only and retained:
        data['retained'] = True
    if shape_only and sustained:
        data['sustained'] = True
    if not confirmed and not shared:
        return data
    # The detail model was trained on narrow near-frontal runway passes. All metric
    # hypotheses assume that viewing regime and the selected aircraft dimensions.
    orientation = np.median(np.stack([b.orientation for b,use in zip(boxes,recent) if use]),axis=0)
    data['attitude'] = dict(heading_deg=float((az+180+orientation[0])%360),
                            pitch_deg=float(orientation[1]),roll_deg=float(orientation[2]))
    span = SPAN[top]
    ranges = lens.f*span/widths
    select = times>=times[-1]-2.5
    span_range = float(fit(times[select],ranges[select,None])[0,0])
    if not np.isfinite(span_range) or span_range<=0:
        return data
    data['size_range_m'] = span_range
    if runway:
        select &= np.isfinite(along)
        if not select[-1] or select.sum()<3:
            return data
        t = times[select]
        values = along[select]
        distance = float(fit(t,values[:,None])[0,0])
        method = 'assumed_centerline_'+runway
    else:
        # The span fit above already used this exact set of exposures.
        if select.sum()<3:
            return data
        distance = span_range
        method = 'frontal_span'
    if not 50<=distance<=10000 or not .65<distance/span_range<1.55:
        return data
    point = lens.eye+ray*distance
    lon,lat,h = llh(point)
    metric = dict(method=method,span_m=float(span),range_m=distance,enu_m=point.tolist(),lon=float(lon),lat=float(lat),
                  ellipsoid_m=float(h),approx_msl_m=float(h-geoid),ground_speed_mps=None,
                  vertical_speed_mps=None,course_deg=None)
    if runway and t[-1]-t[0]>=1.25 and len(t)>=8:
        cloud = rays[select]*values[:,None]
        pos, velocity = fit(t,cloud)
        residual = np.linalg.norm(cloud-pos-(t-t[-1])[:,None]*velocity,axis=1)
        speed = np.linalg.norm(velocity[:2])
        metric['fit_mad_m'] = float(np.median(residual))
        if speed<=140 and abs(velocity[2])<=30 and metric['fit_mad_m']<max(3.,distance*.009):
            metric.update(ground_speed_mps=float(speed),vertical_speed_mps=float(velocity[2]),
                          course_deg=direction(velocity)[0] if speed>4 else None)
    data.update(status='conditional',metric=metric)
    return data
