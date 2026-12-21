"""Check static sunlight shadows in the real UE images against projected local geometry.
The reference excludes the propeller, landing gear, penumbra and canopy occluders.
These are alignment diagnostics, not a physical irradiance measurement.
"""
from lamp_check import lens_of,clock,Fleet,ROOT,read,axes,np,cv2,export
from wet_registration import load
from ground import Ground
from shadow_validation import mesh
from pathlib import Path
import sys
cv2.setNumThreads(1)

def ground_hit(ground,points,sun):
    assert sun[2]>.08
    xyz=points.copy()
    for _ in range(5):
        z=ground.z(xyz[:,:2])
        xyz=points-((points[:,2]-z)/sun[2])[:,None]*sun
    assert np.max(abs(ground.z(xyz[:,:2])-xyz[:,2]))<.02
    return xyz

def raster(lens,pts,tri,scale=24):
    # Grazing shadows may cover less than one row. Restrict supersampling
    # to the projected box to reduce edge inflation on subpixel surfaces.
    uv,visible=lens.project(pts)
    assert visible.mean()>.1
    x,y=np.maximum(0,np.floor(uv.min(axis=0)-1).astype(int))
    right,bottom=np.minimum([lens.w,lens.h],np.ceil(uv.max(axis=0)+2).astype(int))
    w,h=right-x,bottom-y
    assert w>0 and h>0
    mask=np.zeros((h*scale,w*scale),np.uint8)
    vertices=np.rint(((uv-[x,y]+.5)*scale-.5)*16).astype(np.int32)
    for polygon in vertices[tri]:cv2.fillConvexPoly(mask,polygon,255,shift=4)
    out=np.zeros((lens.h,lens.w),'f')
    out[y:bottom,x:right]=cv2.resize(mask,(w,h),interpolation=cv2.INTER_AREA).astype('f')/255.
    return out

def footprint(ground,fleet,path,t):
    actor=t['actor']
    w=t['weather']
    sun=axes(w['sun_azimuth'],w['sun_elevation'])[0]
    pose=fleet.at(clock(path,fleet,actor))[actor]
    verts,tri=mesh(actor)
    xyz=pose[:3]+verts@axes(*pose[3:])
    return xyz,ground_hit(ground,xyz,sun),tri

def compare(ground,fleet,before,v1,v2,test=False,extra=None):
    t=read(before/'trial.json')
    xyz,hits,tri=footprint(ground,fleet,before,t)
    results=[]
    for i in (0,1):
        lens=lens_of(t,i)
        body=raster(lens,xyz,tri)
        shadow=raster(lens,hits,tri)
        # The actual airframe is in front of the projected ground shadow.
        expected=(shadow>.24)&(body<.55)
        fraction=shadow*(1.-body)
        if not expected.any():continue
        core=cv2.dilate(expected.astype('uint8'),np.ones((3,3),'u1'))>0
        region=cv2.dilate(core.astype('uint8'),np.ones((19,19),'u1'))>0
        base=load(before,i,lens.h)
        for other in ([v1,v2,extra] if extra else [v1,v2]):
            m=read(other/'trial.json')
            if not test:
                assert m['solar']==(other!=v1)
                if other==extra:assert m['lenses'][f'cam{i}']['solar_mode']==2
            q=lens_of(m,i)
            assert np.allclose(lens.eye,q.eye) and np.allclose(lens.R,q.R,atol=1e-6)
            assert lens.f==q.f and t['lenses'][f'cam{i}']['ev']==m['lenses'][f'cam{i}']['ev']
            assert abs(t['weather']['sun_azimuth']-m['weather']['sun_azimuth'])<.001
            delta=base-load(other,i,q.h)
            dark=delta>=4
            neighborhood=dark&region
            n=int(neighborhood.sum())
            results.append(dict(run=other.parent.name,actor=t['actor'],eye=i,
                visible_body_shadow=int(expected.sum()),darkened_near=n,
                projected_area_px=round(float(fraction.sum()),3),
                fractional_area_covered=round(float(fraction[dark].sum()/fraction.sum()),4),
                fractional_precision=round(float(fraction[neighborhood].sum())/n,4) if n else '',
                intersection=int((expected&dark).sum()),union_near=int((expected|neighborhood).sum()),
                local_iou=round(float((expected&dark).sum())/(expected|neighborhood).sum(),4),
                darkened_within_1px=int((dark&core).sum()),
                overlap_pct=round(100*float((dark&core).sum())/n,2) if n else '',
                covered_pct=round(100*float((expected&dark).sum())/expected.sum(),2),
                peak_darkening=int(delta[region].max()),other_darkened=int((dark&~region).sum()),
                fps=round(m['stats']['delivery_fps'],2)))
    return results

def run(test=False):
    g=Ground()
    fleet=Fleet()
    if test:
        for d in ('T3_clean0_2050','T3_clean0_2270'):
            for path in sorted((ROOT/d).glob('*_rotate')):
                rows=compare(g,fleet,path,path,path,True)
                assert all(r['darkened_near']==0 for r in rows)
                print(path.name,[(r['eye'],r['visible_body_shadow']) for r in rows])
        return
    rows=[]
    for hour in (1500,2270):
        paths=[ROOT/f'S4_sun{i}_{hour}' for i in range(3)]
        if any(read(d/'state.json',{}).get('stage')!='complete' for d in paths):continue
        sub=ROOT/f'S5_sun3_{hour}'
        integrated=read(sub/'state.json',{}).get('stage')=='complete'
        for shot in sorted(paths[0].glob('*_rotate')):
            rows.extend(compare(g,fleet,*(p/shot.name for p in paths),extra=sub/shot.name if integrated else None))
    for r in rows:
        if not r['eye']:print(*r.values())
    for run in sorted({r['run'] for r in rows}):
        x=[r for r in rows if r['run']==run and r['eye']==0]
        if x:print(run,'main camera local intersection/union',round(sum(r['intersection'] for r in x)/sum(r['union_near'] for r in x),4),
                   'mean trial fps',round(np.mean([r['fps'] for r in x]),2))
    if rows:export('sunlight_check.csv',rows)
if __name__=='__main__':run('--test' in sys.argv)
