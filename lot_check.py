"""Compare matched parking finishes within known projections of the synthetic vehicles.
Projected triangles approximate regions only. Other objects may obscure part of a panel.
No detections or object search.
"""
from night_report import ROOT,read,export
from hybrid_site import base
from audit_tiles import inspect
from optics import lens_from_record
import cv2,numpy as np
cv2.setNumThreads(1)

def surface():
    xyz,f,uv,_,_=inspect(base/'Hybrid/forecourt.glb')
    coords=uv*np.array([8,4])
    swatches=coords[:,0].astype(int)+8*coords[:,1].astype(int)
    color=swatches[f[:,0]]
    take=(color<8)|((color>=11)&(color<=13))
    return xyz,f[take],1+(color[take]>=11).astype('u1')

def regions(lens,mesh):
    xyz,f,values=mesh
    uv,ok=lens.project(xyz)
    distance=np.linalg.norm(xyz-lens.eye,axis=1)
    tri=uv[f]
    area=np.abs(np.linalg.det(tri[:,1:]-tri[:,:1]))*.5
    keep=np.where(ok[f].all(axis=1)&(area>1.))[0]
    order=keep[np.argsort(-distance[f[keep]].mean(axis=1))]
    mask=np.zeros((lens.h,lens.w),'u1')
    for index in order:
        cv2.fillConvexPoly(mask,np.rint(tri[index]*16).astype('i'),int(values[index]),shift=4)
    # Keep separate paint and glass interiors, away from uncertain edge coverage.
    for code,name in [(1,'paint'),(2,'glass')]:
        m=cv2.erode((mask==code).astype('u1'),np.ones((3,3),np.uint8)).astype(bool)
        if m.sum()>160:yield name,m

def compare(left,right,hour):
    a,b=[read(d/'trial.json') for d in (left,right)]
    assert a['edge']==b['edge'] and a['grid']==b['grid']
    rows=[];mesh=surface()
    for i in range(6):
        for param in ('right','forward','up','enu','ev','f_px','projection','height','falloff_ev','fringe_px'):
            assert np.allclose(a['lenses'][f'cam{i}'][param],b['lenses'][f'cam{i}'][param],rtol=0,atol=1e-6)
        lens=lens_from_record(dict(edge=a['edge'],cameras=a['lenses']),i,True)
        zones=list(regions(lens,mesh))
        if not zones:continue
        for name,m in zones:
            def values(p):
                im=cv2.imdecode(np.fromfile(p/f'Camera{i}.png',np.uint8),1)
                return im[:lens.h][m].astype('f')@np.array([.0722,.7152,.2126],'f')
            x,y=values(left),values(right)
            delta=abs(x-y)
            rows.append(dict(hour=hour/100,eye=i,surface=name,pixels=len(x),
                before=float(np.median(x)),after=float(np.median(y)),p99_before=float(np.percentile(x,99)),
                p99_after=float(np.percentile(y,99)),mean_abs_change=float(delta.mean()),
                changed_over_3_pct=float(100*(delta>3).mean()),above_245_pct=float(100*(y>=245).mean())))
    return [{k:round(v,3) if type(v)==float else v for k,v in r.items()} for r in rows]

if __name__=='__main__':
    same=ROOT/'E_fill2_rigfilm/00_B739_ring'
    test=compare(same,same,2050)
    assert len(test)>=4 and not any(r['mean_abs_change'] for r in test)
    print('Matched control',[(r['eye'],r['surface'],r['pixels']) for r in test])
    out=[]
    for h in (2050,1450):
        dirs=[ROOT/f'H2_lot{j}_{h}/00_B739_ring' for j in (0,1)]
        if all((p/'trial.json').is_file() for p in dirs):out.extend(compare(*dirs,h))
    if out:
        export('parking_finish.csv',out)
        for r in out:print(*r.values())
