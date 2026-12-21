"""Simplified building envelopes and distant canopy surfaces from local Volusia EPT."""
from sitegeo import ROOT,enu,llh,roof_xy,geoid,save_json,np,read_json
from registration import extent,xy
from ground import Ground
import cv2,mapbox_earcut
from PIL import Image
cam=enu(*roof_xy,22.38+geoid)
half=2660
def indices(p):
    return np.rint((p[:,:2]*[1,-1]+half)).astype(np.int32)
def near_park(p):
    return (np.abs(p[:,:2]-cam[:2])<[254,254]).all(1)

def materials(rgb):
    rng=np.random.default_rng(78)
    atlas=np.empty((2560,2048,3),np.uint8)
    atlas[:2048]=cv2.resize(rgb,(2048,2048),interpolation=cv2.INTER_AREA)
    for j in range(4):
        wall=atlas[2048+j*128:2048+(j+1)*128]
        wall[:]=[[156,160,160],[130,142,148],[165,161,149],[121,132,135]][j]
        wall[8:12]=[99,97,92]
        wall[105:120]=[100,100,98]
        if j==2:
            # Ribbed siding and hangar doors
            wall[:,::5]=[135,130,126]
            for x in range(0,2048,200):
                wall[32:120,x+9:x+186]=[136,135,133]
                wall[34:120:10,x+9:x+186]=[115,115,112]
                wall[44:53,x+9:x+186]=[70,58,50]
        else:
            wall[26:84]=[81,66,53]
            wall[21:24]=[100,103,104]
            wall[26:86,::9]=[125,122,118]
            wall[:,::40]=[182,178,174]
            wall[:,1::40]=[138,139,143]
            if j==3:wall[62:67]=[115,112,110]
        wall[:]=np.clip(wall.astype(float)+rng.normal(0,2,wall.shape[:2])[:,:,None],0,255)
    return atlas

def buildings(glb,rgb,returns,ground,review):
    pts=returns[returns[:,3]==6,:3]
    # One metre occupancy. Exclude only roofs handled by the higher-resolution park reconstruction.
    ij=indices(pts)
    binary=np.zeros((half*2,half*2),np.uint8)
    binary[ij[:,1],ij[:,0]]=255
    region=cv2.dilate(binary,np.ones((3,3),np.uint8))
    kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(5,5))
    region=cv2.morphologyEx(region,cv2.MORPH_CLOSE,kernel)
    region=cv2.morphologyEx(region,cv2.MORPH_OPEN,kernel)
    contours=cv2.findContours(region,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]
    labels=np.zeros_like(region,dtype=np.int32)
    footprints=[]
    for contour in sorted(contours,key=cv2.contourArea,reverse=True):
        area=cv2.contourArea(contour)
        if area<70:continue
        rect=cv2.minAreaRect(contour)
        w,h=rect[1]
        if min(w,h)<4:continue
        if area>.81*w*h:
            p=cv2.boxPoints(rect)
        else:p=cv2.approxPolyDP(contour,2.1,True).reshape(-1,2)
        if len(p)<3:continue
        p=(p-half)*[1,-1]
        footprints.append((p,area))
        cv2.drawContours(labels,[contour],0,len(footprints),-1)
    groups=labels[ij[:,1],ij[:,0]]
    order=np.argsort(groups)
    offsets=np.cumsum(np.bincount(groups,minlength=len(footprints)+1))
    centres=np.array([p.mean(0) for p,area in footprints])
    base=ground.z(centres)
    vertices=[];uv=[];faces=[];metadata=[]
    lookup=np.full(region.shape,-100.,'f')
    for i,(poly,area) in enumerate(footprints):
        q=pts[order[offsets[i]:offsets[i+1]]]
        if len(q)<10 or near_park(q).mean()>.5:continue
        roof=float(np.percentile(q[:,2],64))
        if roof-base[i]<2.45:continue
        p=np.column_stack((poly,np.full(len(poly),roof)))
        count=len(p)
        corners=np.ascontiguousarray(p[:,:2])
        tris=mapbox_earcut.triangulate_float64(corners,np.array([count],np.uint32)).reshape(-1,3)
        if len(tris)==0:continue
        cv2.fillPoly(lookup,[indices(p)],roof)
        # Most orthophotos include oblique edges. Inset the sample slightly.
        sample=p*.965+p.mean(0)*.035
        xytex=xy(llh(sample),extent)*.5
        cv2.polylines(review,[np.rint(xytex*.75).astype('i')],True,(108,205,235),1,cv2.LINE_AA)
        n=len(vertices)
        vertices.extend(p);uv.extend(xytex);faces.extend(tris+n)
        anchor=min(roof-3.,base[i]-1.5)
        hangar=abs(centres[i,0])<1650 and -660<centres[i,1]<800 and area>450
        tint=2 if hangar else [0,1,3][i%3]
        floors=1 if hangar else int(np.clip(np.rint((roof-base[i])/4.4),1,9))
        for a,b in zip(p,np.roll(p,-1,axis=0)):
            length=np.linalg.norm(a-b)
            if length<.01:continue
            x=5;y=2048+tint*128+5
            width=np.clip(length*10,16,2036)
            for f in range(floors):
                top=roof-(roof-anchor)*f/floors
                bottom=roof-(roof-anchor)*(f+1)/floors
                m=len(vertices)
                vertices.extend([(*a[:2],top),(*b[:2],top),(*b[:2],bottom),(*a[:2],bottom)])
                uv.extend([[x,y],[x+width,y],[x+width,y+118],[x,y+118]])
                faces.extend([[m,m+1,m+2],[m,m+2,m+3]])
        metadata.append([*centres[i].tolist(),roof,float(base[i]),area,len(q)])
    print('district envelopes',len(metadata),'triangles',len(faces),flush=True)
    save_json('Results/envelopes.json',dict(columns=['e','n','roof_u','ground_u','area_m2','returns'],items=metadata))
    return glb('district.glb',np.asarray(vertices),faces,np.asarray(uv)/[2048,2560],materials(rgb)),region,lookup

def canopy(glb,returns,ground,mask,review):
    # Approximate continuous foliage for remote silhouettes. Six metre sample interval.
    step=6
    side=(2*half)//step+1
    height=np.full((side,side),-100,'f')
    count=np.zeros_like(height,'i')
    keepout=cv2.dilate(mask,np.ones((7,7),np.uint8))
    for j in range(0,len(returns),500000):
        q=returns[j:j+500000]
        pts=q[(q[:,3]==1)&~near_park(q)&(q[:,2]>-5)&(q[:,2]<34)]
        ix,iy=indices(pts).T
        good=keepout[iy,ix]==0
        ab=((iy[good]+step//2)//step,(ix[good]+step//2)//step)
        np.maximum.at(height,ab,pts[good,2])
        np.add.at(count,ab,1)
    y,x=np.indices(height.shape)
    q=np.stack([x*step-half,half-y*step],axis=2)
    # Approximate heights suffice here, exact Ground.z still controls aircraft.
    u=(q[:,:,0]-ground.grid[256,0,0])/(ground.grid[256,-1,0]-ground.grid[256,0,0])
    v=(q[:,:,1]-ground.grid[0,256,1])/(ground.grid[-1,256,1]-ground.grid[0,256,1])
    z=cv2.remap(ground.grid[:,:,2].astype('f'),(u*512).astype('f'),(v*512).astype('f'),cv2.INTER_LINEAR)
    tree=(height-z>4.5)&(height-z<30)&(count>=2)
    enough=cv2.boxFilter(tree.astype('f'),-1,(3,3),normalize=False)>=3
    tree&=enough
    tree&=cv2.remap(keepout,(x*step).astype('f'),(y*step).astype('f'),cv2.INTER_NEAREST)==0
    tree&=~near_park(q.reshape(-1,2)).reshape(tree.shape)
    rng=np.random.default_rng(343)
    q=q+rng.uniform(-1.2,1.2,q.shape)
    from foliage import groves
    positions,faces,uv,texture=groves(q,z,height,tree)
    from airside import zone_index
    tree[tree]=zone_index(q[tree])==0
    pixels=np.rint(xy(llh(np.column_stack([q[tree],height[tree]])),extent)*.375).astype(int)
    review[pixels[:,1],pixels[:,0]]=[125,195,80]
    print('canopy vertices',tree.sum(),'triangles',len(faces),flush=True)
    return glb('groves.glb',positions,faces,uv,texture),np.where(tree,height+.38,-100.)

def district(glb,rgb):
    returns=np.load(ROOT/'Data/Lidar/district.npy',mmap_mode='r')
    ground=Ground()
    review=cv2.resize(rgb,(1536,1536),interpolation=cv2.INTER_AREA)
    b,mask,build=buildings(glb,rgb,returns,ground,review)
    t,trees=canopy(glb,returns,ground,mask,review)
    from flight import Fleet
    g=Fleet()
    # Conservative 2D footprint buffers, then measure vertical separation on overflight.
    distance=cv2.distanceTransform((build<-90).astype(np.uint8),cv2.DIST_L2,5)
    treebuf=6*cv2.distanceTransform((trees<-90).astype(np.uint8),cv2.DIST_L2,5)
    dims={q['id']:q['dimensions'] for q in read_json('Data/scene.json')['aircraft']}
    check={}
    for name,track in g.tracks.items():
        radius=int(np.ceil(max(dims[name][:2])/2+1.5))
        low=track[track[:,2]<64,:3]
        x,y=indices(low).T
        ok=(x>10)&(y>10)&(x<half*2-10)&(y<half*2-10)
        x,y=x[ok],y[ok]
        dz=low[ok,2]
        taxi=dz<1.5
        roof=cv2.dilate(build,np.ones((2*radius+1,2*radius+1),'uint8'))[y,x]
        from scipy.spatial import cKDTree
        cy,cx=np.nonzero(trees>-90)
        # Maximum shift of a canopy vertex from its 6 m cell centre is 1.7 m.
        # Remaining 8.6 m allowance exceeds the 5.9 m maximum crossed crown radius.
        idx=cKDTree(np.stack([cx,cy],1)*6)
        pairs=idx.query_ball_point(np.column_stack([x,y]),radius+10.3)
        crown=np.array([trees[cy[g],cx[g]].max() if g else -100 for g in pairs])
        def clearance(h):
            valid=h>-90
            return float((dz-h)[valid].min()) if valid.any() else None
        check[name]=dict(buffer_radius=radius,ground_building_distance_m=float(distance[y[taxi],x[taxi]].min()),
                         ground_canopy_sample_distance_m=float(treebuf[(y[taxi]+3)//6,(x[taxi]+3)//6].min()),
                         low_pass_roof_gap_m=clearance(roof),low_pass_crown_gap_m=clearance(crown))
    save_json('Results/district_check.json',check)
    print(check,flush=True)
    Image.fromarray(review[:,:,::-1]).crop((0,146,1536,1390)).resize((1152,933),Image.Resampling.LANCZOS).save(ROOT/'Results/District.png')
    return [b,t]
if __name__=='__main__':
    from tiles import rgb,glb
    save_json('Results/district_tiles.json',district(glb,rgb))
