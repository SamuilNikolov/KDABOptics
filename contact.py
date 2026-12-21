"""Attitude and ground contact on the rendered KDAB triangulation for kinematic playback."""
from ground import *
from scipy.spatial import ConvexHull
paths={'C172P':'Cessna/C172Airframe.obj','DA42':'Fleet/DA42VI/DA42VI_Proxy.obj',
       'DA62':'Fleet/DA52_DA62/DA52_Prototype_Mock.obj','A320neo':'Fleet/A320neo/A320neo.obj',
       'B739':'Fleet/B737_900ER/B737_900ER.obj'}
def load_mesh(key):
    vertices=[];ids=set()
    variant=ROOT/f'SourceAssets/Optical/Lab{key}/Lab{key}.obj'
    path=variant if variant.exists() else ROOT/'SourceAssets'/paths[key]
    for line in path.read_text().splitlines():
        if line.startswith('v '):vertices.append([float(f) for f in line.split()[1:4]])
        if line.startswith('f '):ids.update(int(v.split('/')[0])-1 for v in line.split()[1:])
    # OBJ nose points along -X. OBJ import reverses Y, then model yaw alignment is 180 degrees.
    return np.asarray(vertices)[sorted(ids)]*[-.01,.01,.01]
def support(v):
    # Pitch positive nose up. The minimum is over referenced vertices, not the pivot or AABB.
    nose=v[:,0]>np.ptp(v[:,0])*.27
    def diff(a):
        z=v[:,2]*np.cos(a)+v[:,0]*np.sin(a)
        return z[nose].min()-z[~nose].min()
    a,b=np.radians([-8.,8.])
    assert diff(a)<0<diff(b)
    for _ in range(42):
        mid=(a+b)/2
        if diff(mid)<0:a=mid
        else:b=mid
    # Retain all hull vertices that can touch during rotation, including the aft fuselage.
    h=v[ConvexHull(v).vertices]
    # The global convex hull drops the inboard tire patches on dual-wheel
    # gear. Those can be the limiting contacts across adjacent DEM facets.
    zs=v[:,2]*np.cos(mid)+v[:,0]*np.sin(mid)
    contact=np.unique(v[zs<zs.min()+.01],axis=0)
    h=np.unique(np.vstack([h,contact]),axis=0)
    return dict(static_pitch_deg=float(np.degrees(mid)),lift_m=float(-zs.min()),
                contacts_fru_m=contact.tolist(),hull=h.tolist())
class Gear:
    def __init__(self,key,ground):
        self.g=ground
        model=read_json('Data/gear.json')[key]
        self.pitch=model['static_pitch_deg']
        self.hull=np.array(model['hull'])
        self.contacts=np.array(model['contacts_fru_m'])
    def settle(self,xy,heading,rotation=0.,full=False):
        # rotation is additional pitch relative to static ground attitude.
        xy=np.atleast_2d(xy)
        angle=np.broadcast_to(np.radians(heading),len(xy))
        F=np.column_stack([np.sin(angle),np.cos(angle)])
        R=np.column_stack([np.cos(angle),-np.sin(angle)])
        z,normal=self.g.sample(xy)
        grade=-normal[:,:2]/normal[:,2,None]
        pitch=np.arctan((F*grade).sum(axis=1))+np.radians(self.pitch)
        roll=-np.arctan((R*grade).sum(axis=1))
        def clearance(points):
            f,r,h=points.T
            rel=h*c(roll[:,None])-r*s(roll[:,None])
            side=r*c(roll[:,None])+h*s(roll[:,None])
            up=f*s(pitch[:,None])+rel*c(pitch[:,None])
            forward=f*c(pitch[:,None])-rel*s(pitch[:,None])
            sample=xy[:,None,:]+forward[:,:,None]*F[:,None,:]+side[:,:,None]*R[:,None,:]
            return self.g.z(sample)-up
        # Refit to the three actual contact patches when a wheel crosses a terrain triangle edge.
        f,r,h=self.contacts.T
        nose=f>np.ptp(self.hull[:,0])*.27
        groups=(nose,(~nose)&(r<0),(~nose)&(r>0))
        jac=np.column_stack([f,-r,np.ones(len(f))])
        for _ in range(3):
            heights=clearance(self.contacts)
            active=np.column_stack([np.argmax(np.where(mask,heights,-np.inf),axis=1) for mask in groups])
            rhs=np.take_along_axis(heights,active,axis=1)
            dp,dr,_=np.linalg.solve(jac[active],rhs[:,:,None])[:,:,0].T
            pitch+=dp;roll+=dr
        pitch+=np.radians(rotation)
        heights=clearance(self.hull if full or np.any(rotation) else self.contacts)
        z=heights.max(axis=1)
        return z,np.degrees(pitch),np.degrees(roll),z[:,None]-heights

def check():
    cfg={k:support(load_mesh(k)) for k in paths}
    save_json('Data/gear.json',cfg)
    g=Ground()
    report={}
    for key,model in cfg.items():
        gear=Gear(key,g)
        start,vec,L=runways['07L']
        xy=start[:2]+vec[:2]*np.linspace(30,L-30,300)[:,None]
        heading=np.degrees(np.arctan2(*vec[:2]))
        z,p,r,gaps=gear.settle(xy,heading)
        full_z,*_=gear.settle(xy,heading,full=True)
        peak=1000*max(full_z-z)
        f,r,_=gear.contacts.T
        nose=f>np.ptp(gear.hull[:,0])*.27
        patch_gap=max(gaps[:,mask].min(axis=1).max() for mask in [nose,~nose&(r<0),~nose&(r>0)])
        entry=dict(static_pitch_deg=gear.pitch,static_adjustment_cm=model['lift_m']*100,
                   max_gear_patch_gap_mm=patch_gap*1000,
                   max_contact_gap_mm=gaps.max()*1000,peak_clipping_mm=peak,
                   contact_samples=len(gear.contacts),hull_vertices=len(gear.hull))
        # First angle where a non-wheel support point (usually the tail) starts controlling height.
        points=gear.hull
        deg=np.arange(0,19,.05)
        alpha=np.radians(gear.pitch+deg)[:,None]
        zrel=points[:,0]*s(alpha)+points[:,2]*c(alpha)
        tail=points[:,0]<(-.20*np.ptp(points[:,0]))
        wheel=points[:,2]<.15
        gap=zrel[:,tail].min(axis=1)-zrel[:,wheel].min(axis=1)
        limit=np.where(gap<.10)[0]
        entry['flat_rotation_limit_10cm_margin_deg']=float(deg[limit[0]]) if limit.size else None
        print(key,entry)
        report[key]=entry
        assert abs(gear.pitch)<6 and peak<10 and patch_gap<.001
    save_json('Results/contact.json',report)
if __name__=='__main__':check()
