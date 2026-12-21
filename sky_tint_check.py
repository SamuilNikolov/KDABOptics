"""Angularly balanced colour diagnostics for the six fisheye sightlines.
Select one contributing lens per sky direction by centrality. No assumption
that the input coverage coefficient is an observed cloud fraction.
"""
from night_report import ROOT,export,read
from optics import lens_from_record,np
import cv2
cv2.setNumThreads(1)
def sky(path):
    trial=read(path/'trial.json')
    settings=trial['weather']
    clouds=settings['clouds']
    n=30000
    # Uniform solid angle, excluding ground, low skyline and direct sun.
    z=np.linspace(np.sin(np.radians(10)),1,n)
    az=np.pi*(3.-np.sqrt(5))*np.arange(n)
    xy=np.sqrt(1-z*z)
    ray=np.column_stack((xy*np.cos(az),xy*np.sin(az),z))
    azi,el=np.radians([settings['sun_azimuth'],settings['sun_elevation']])
    sun=np.array([np.cos(el)*np.sin(azi),np.cos(el)*np.cos(azi),np.sin(el)])
    ray=ray[(ray@sun)<np.cos(np.radians(10))]
    colors=np.zeros_like(ray)
    best=np.full(len(ray),-2.)
    picks=np.full(len(ray),-1)
    for i in range(6):
        cam=lens_from_record(dict(edge=trial['edge'],cameras=trial['lenses']),i,True)
        px,good=cam.project(cam.eye+ray*1000)
        scores=ray@cam.R[0]
        take=good&(scores>best)&(np.linalg.norm(px-cam.center,axis=1)<cam.radius-2)
        if not take.any():continue
        img=cv2.imdecode(np.fromfile(path/f'Camera{i}.png',np.uint8),cv2.IMREAD_COLOR)
        y,x=np.rint(px[take]).astype(int).T[::-1]
        assert np.all((y>=0)&(y<cam.h)&(x>=0)&(x<cam.w))
        colors[take]=img[y,x,::-1]
        picks[take]=i
        best[take]=scores[take]
    keep=picks>=0
    assert keep.mean()>.95
    rgb=colors[keep]
    luma=rgb@[.2126,.7152,.0722]
    blue=(rgb[:,2]-rgb[:,0])/np.maximum(rgb[:,2]+rgb[:,0],10.)
    q=lambda x:round(float(x),3)
    result=dict(tag=path.parent.name,sky_samples=int(keep.sum()),coverage_input=q(clouds['coverage']),
        density_input=q(clouds['density']),sun_elev_deg=q(settings['sun_elevation']),
        sky_luma_p10=q(np.percentile(luma,10)),sky_luma_median=q(np.median(luma)),
        sky_luma_p90=q(np.percentile(luma,90)),blue_excess_median=q(np.median(blue)),
        blue_excess_p90=q(np.percentile(blue,90)),strong_blue_pct=q(100*np.mean(blue>.25)),
        fps=q(trial['stats']['delivery_fps']))
    return result
def study():
    results=[]
    for name in ['X_sky*','X2_dusk*','X3_cover*']:
        for run in sorted(ROOT.glob(name)):
            if read(run/'state.json',{}).get('stage')!='complete':continue
            rows=sky(run/'00_B739_ring')
            print(*rows.values())
            results.append(rows)
    export('sky_colour.csv',results)
if __name__=='__main__':study()
