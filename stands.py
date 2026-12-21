"""Populate the terminal and training ramp with grounded, static visual clutter.
Use bright-return rows in the cached aerial image as candidate parking slots.
No parked airplane is an input to the controlled aircraft tracker or radio model.
"""
from ramp_scan import en,basis,out,map_source,cv2,np
from landmarks import basis as rotate
from scenery_scan import read_json,save_json,original,inspect
from optics import axes
from ground import Ground
from contact import Gear
from airframe_pose import posed_hull
from flight import Fleet
from scipy.signal import find_peaks
from scipy.spatial import ConvexHull
from itertools import combinations


rows=[(-102.,-45.2,11.92,1),(-78.5,18.1,12.13,1),(-49.6,17.,15.84,-1)]
def taxi_line(row):return (-89.9,-65.7,-65.7)[row]
def match():
    x=np.arange(720)*.5-180;y=250-np.arange(1000)*.5
    gray=map_source(360,500,.5).mean(2)
    points=[];marks=[]
    for row,(x0,origin,spacing,sign) in enumerate(rows):
        energy=np.maximum(0.,gray[:,abs(x-x0)<7]-145).mean(1)
        peaks,_=find_peaks(energy,height=12.,distance=18)
        sites=y[peaks]
        for slot in range(-15,31):
            y0=origin-slot*spacing
            if not -204<=y0<=135:continue
            marks.append([row,slot,x0,y0,sign])
            i=np.argmin(abs(sites-y0))
            if abs(sites[i]-y0)>min(4.9,spacing*.41):continue
            points.append(dict(row=row,slot=slot,mark=[x0,y0],peak_y=float(sites[i]),score=float(energy[peaks[i]])))
    return points,marks

def generate():
    planes=[];population,marks=match()
    for item in population:
        i=item['row'];slot=item['slot']
        x,y=item['mark']
        sign=rows[i][-1]
        key='C172P' if i<2 else ('DA42' if slot%4!=1 else 'DA62')
        heading=np.degrees(np.arctan2(*basis[0]))+(180 if sign<0 else 0)
        planes.append(dict(id=f'T{len(planes)+1:02d}',model=key,position=en([x,y]),
            heading=float(heading),source='training',mark=item))
    # Pick two separated gates, clearing the parked baggage trains, apron lamps
    # and bridge ends. The boarding bridges are intentionally not connected.
    for model,sign,y,x in [('A320neo',1.,-10.,55.45),('B739',-1.,42.,54.15)]:
        point=np.array([sign*x,y])@rotate(-10.2)[:2,:2]+[-290,390]
        planes.append(dict(id='P1' if sign>0 else 'P2',model=model,position=point,heading=280.2 if sign>0 else 100.2,source='pier'))
    return planes,marks

def intersects(shape,faces):
    # Clip each nearby triangle against the planes of the complete 3D hull.
    for tri in faces:
        d=tri@shape[:,:3].T+shape[:,3]
        if np.any(d.min(0)>1e-5):continue
        poly=tri.copy()
        for plane in shape[d.max(0)>1e-5]:
            dist=poly@plane[:3]+plane[3]-1e-5
            if dist.min()>0:poly=[];break
            if dist.max()<=0:continue
            next_pts=[]
            for j,z in enumerate(dist):
                if (dist[j-1]>0)!=(z>0):
                    next_pts.append(poly[j]+(poly[j-1]-poly[j])*(z/(z-dist[j-1])))
                if z<=0:next_pts.append(poly[j])
            poly=np.asarray(next_pts)
            if len(poly)==0:break
        if len(poly):
            print('intersection',tri.round(2))
            return True
    return False

def run():
    planes,marks=generate()
    ground=Ground()
    gears={k:Gear(k,ground) for k in {a['model'] for a in planes}}
    fleet=Fleet()
    outlines=[];routes=[];hulls=[]
    for i,p in enumerate(planes):
        model=p['model'];gear=gears[model];xy=p.pop('position')
        heading=p['heading']
        z,pitch,roll,gaps=gear.settle(xy,heading)
        full,_,_,_=gear.settle(xy,heading,full=True)
        f,r,_=gear.contacts.T
        nose=f>np.ptp(gear.hull[:,0])*.27
        residual=[float(gaps[0,k].min()+.004) for k in (nose,~nose&(r<0),~nose&(r>0))]
        assert max(residual)<.005 and min(residual)>.0039
        assert (z+.004-full)[0]>=0
        lab=[*map(float,xy),float(z[0]+.004)]
        pose=[heading,float(pitch[0]),float(roll[0])]
        shaft=round(i*137.51%360,2)
        h=posed_hull(model,1.,shaft)@axes(*pose)+lab
        clearance=h[:,2]-ground.z(h[:,:2])
        assert clearance.min()>-.001,(p,clearance.min())
        p.update(enu=lab,attitude=pose,shaft=shaft,patch_gaps_mm=(1000*np.array(residual)).tolist(),
                 hull_gap_mm=float(clearance.min()*1000),height_top=float(h[:,2].max()))
        p.pop('heading')
        planar=cv2.convexHull(h[:,:2].astype('f'))
        outlines.append(planar);hulls.append(h)
        radius=np.linalg.norm(h[:,:2]-xy,axis=1).max()
        for key,track in fleet.tracks.items():
            size=np.linalg.norm(gears[key].hull,axis=1).max()
            test=track[track[:,2]<h[:,2].max()+size+4]
            dist=np.linalg.norm(test[:,:2]-xy,axis=1).min()-radius-size
            routes.append(float(dist))
    assert min(routes)>4,min(routes)
    gaps=[]
    for i,j in combinations(range(len(planes)),2):
        a,b=outlines[i],outlines[j]
        overlap=cv2.intersectConvexConvex(a,b)[0]
        assert overlap<.003,(planes[i]['id'],planes[j]['id'],overlap)
        for c,d in ((a,b),(b,a)):
            gaps.append(min(-cv2.pointPolygonTest(c,tuple(map(float,p)),True) for p in d[:,0,:]))
    assert min(gaps)>.3
    clutter=[];tested=0
    for tile in [original/'landmarks.glb',out/'Build/facilities.glb',out/'Build/neighborhoods.glb',original/'fixtures.glb']:
        v,f,*_=inspect(tile)
        tri=v[f]
        lo,hi=tri.min(1),tri.max(1)
        for p,h in zip(planes,hulls):
            candidates=(hi>=h.min(0)).all(1)&(lo<=h.max(0)).all(1)
            if not candidates.any():continue
            tested+=int(candidates.sum())
            if intersects(ConvexHull(h).equations,tri[candidates]):
                clutter.append([tile.name,p['id']])
    print('Solid aircraft intrusions',clutter,'tested',tested)
    assert not clutter
    from canopy_review import positions
    crowns,heights=positions()
    for p,h in zip(planes,hulls):
        close=np.linalg.norm(crowns[:,:2]-p['enu'][:2],axis=1)<6+np.linalg.norm(h[:,:2]-p['enu'][:2],axis=1).max()
        assert not close.any(),(p['id'],close.sum())
    print('Planes',len(planes),'gaps',min(gaps),min(routes))
    print([(p['model'],p.get('mark',{}).get('slot')) for p in planes])
    report=dict(aircraft=planes,marks=marks,tested_triangles=tested,intersections=clutter,route_buffer_m=min(routes),min_spacing_m=min(gaps),
        notes='Visual clutter only. Illustrative slots inferred from local imagery and terminal geometry. No historical fleet inventory.')
    save_json(out/'parking.json',report)
if __name__=='__main__':run()
