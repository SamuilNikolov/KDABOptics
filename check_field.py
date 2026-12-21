"""Measure fitted scene geometry and validate the delivered binary tiles."""
from sitegeo import ROOT,np,read_json,save_json
from field_surface import W,H,start,forward,right,length,layers
from audit_tiles import inspect,out
from flight import Fleet,Ground
from park_roofs import parcels
from scipy.spatial import cKDTree
import cv2

def runway():
    with np.load(layers) as src:
        intensity=src['reflectance'].astype('f')
    # Cross-check against the bright axial stripe pixels. Only sample intervals
    # between the thresholds that avoid major intersections and aiming bars.
    bands=[]
    for a,b in [(108,274),(375,550),(580,710),(1109,1260),(1310,1440),(1555,1710)]:
        x=np.arange(a,b,dtype='f')[:,None]
        y=np.arange(-10.,10.01,.25,dtype='f')[None,:]
        e,n=(float(start[j])+float(forward[j])*x+float(right[j])*y for j in (0,1))
        z=cv2.remap(intensity,e+W/2-.5,H/2-n-.5,cv2.INTER_LINEAR)
        profile=z.mean(0)
        peak=profile.argmax()
        bands.append(dict(station=[a,b],peak_offset_m=float(y[0,peak]),peak_to_median=float(profile[peak]/np.median(profile))))
    return bands

def park():
    p,f,uv,atlas,_=inspect(out/'park.glb')
    buildings=read_json('Results/buildings.json')
    residuals=[];vertex_error=[];sides=[];sources=0;sections=0
    for i,_,center,_,mat,xy,z,_ in parcels():
        rec=buildings[i]
        if 'sections' not in rec:continue
        sources+=len(z)
        for part in rec['sections']:
            sections+=1
            axes=np.array(part['axes'])
            assert abs(np.linalg.det(axes)+1)<1.e-6
            a,b,t,u=part['footprint']
            ridge=part['ridge']
            C=part['plane']
            def model(x,y):
                return x*C[0]+y*C[1]+C[2]+(np.abs(y-ridge)*C[3] if ridge is not None else 0.)
            x,y=(xy@mat@axes.T).T
            use=(x>a)&(x<b)&(y>t)&(y<u)
            err=abs(z-model(x,y))[use]
            assert abs(np.median(err)-part['median_m'])<1.e-8
            residuals.extend(err)
            # Check actual top faces, front normals and eave positions after float serialization.
            pts=p[part['first']:part['last']]
            xx,yy=((pts[:,:2]-center)@axes.T).T
            is_roof=np.zeros(len(pts),bool)
            is_roof[:4]=True
            if ridge is not None:
                is_roof|=np.isclose(yy,ridge,atol=.00015)&np.isclose(xx,b,atol=.00015)&(abs(pts[:,2]-model(xx,yy))<.0005)
            vertex_error.extend(np.abs(pts[:,2]-model(xx,yy))[is_roof])
            assert np.cross(pts[1]-pts[0],pts[2]-pts[0])[2]>0
            tri=f[(f[:,0]>=part['first'])&(f[:,0]<part['last'])]
            normals=np.cross(p[tri[:,1]]-p[tri[:,0]],p[tri[:,2]]-p[tri[:,0]])
            assert np.linalg.norm(normals,axis=1).min()>1.e-7
            sides.append(part['doors'])
    assert len(residuals)>.9*sources and max(vertex_error)<.0004
    return dict(sections=sections,door_bays=sum(sides),total_returns=sources,assigned=len(residuals),
        roof_abs_m=np.percentile(residuals,[50,90,95,99]).tolist(),over_15cm=int((np.array(residuals)>.15).sum()),
        max_serialized_plane_error_m=float(max(vertex_error)))

def ground_props():
    data=read_json('Results/fixtures.json')
    props=data['fixtures']
    p,f,uv,atlas,_=inspect(out/'fixtures.glb')
    pos=np.array([q['xyz'] for q in props])
    g=Ground()
    radii=[]
    assert len(p)==props[-1]['last']
    for q in props:
        item=p[q['first']:q['last']]-q['xyz']
        radial=np.linalg.norm(item[:,:2],axis=1).max()
        assert radial<=q['radius'] and item[:,2].min()<0 and item[:,2].max()<6.4
        radii.append(radial)
    dz=np.max(abs(pos[:,2]-g.z(pos[:,:2])))
    assert dz<.0001
    # Conservative screen against the actual roll/pitch projected size of
    # the enclosing box. Sample the original knots and both sides of each.
    radii=np.array(radii)
    from flight import sample
    fleet=Fleet()
    report={}
    for ac in read_json('Data/scene.json')['aircraft']:
        key=ac['id']
        length,span,height=ac['dimensions']
        track=fleet.tracks[key]
        t=np.arange(0,len(track)*2)/50
        v=sample(track,t)
        v=v[v[:,2]<34]
        tree=cKDTree(v[:,:2])
        worst=np.inf
        for k,q in enumerate(pos):
            candidates=tree.query_ball_point(q[:2],55)
            if not candidates:continue
            nearby=v[candidates]
            dx,dy=(q[:2]-nearby[:,:2]).T
            yaw,pitch,roll=np.radians(nearby[:,3:]).T
            reach=length/2+abs(np.sin(pitch))*(height+span/2*abs(np.sin(roll)))
            width=span/2+height*abs(np.sin(roll))
            a=abs(dx*np.sin(yaw)+dy*np.cos(yaw))-reach
            b=abs(dx*np.cos(yaw)-dy*np.sin(yaw))-width
            worst=min(worst,np.min(np.hypot(np.maximum(a,0),np.maximum(b,0))-radii[k]))
        report[key]=float(worst)
        assert worst>.5,(key,worst)
    return dict(counts=data['counts'],max_datum_error_m=float(dz),clearance_lower_bound_m=report)

def check():
    record=dict(park=park(),fixtures=ground_props(),crosswind=runway())
    print(record)
    save_json('Results/field_check.json',record)
if __name__=='__main__':check()
