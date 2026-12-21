"""Reconstruct near-field obstructions from the local Volusia returns.

The segmented roof profiles and locations are tied to the cloud. Finishes, seams,
frames and canopy shapes are procedural visual proxies. Dimensions in metres.
"""
from sitegeo import *
import cv2
cam=enu(*roof_xy,22.38+geoid)
angle=np.deg2rad(29.7)
frame=np.array([[c(angle),s(angle),0],[s(angle),-c(angle),0],[0,0,1]])
def roof_survey():
    cloud=np.load(ROOT/'Data/Lidar/points_300_11.npy',mmap_mode='r')
    roof=cloud[cloud[:,3]==6]
    a=(enu(roof[:,0],roof[:,1],roof[:,2]+geoid)-cam*[1,1,0])@frame.T
    inside=(a[:,0]>-12)&(a[:,0]<67)&(a[:,1]>-6)&(a[:,1]<39)
    def fit(lo,hi):
        x,y,z=a[inside&(a[:,0]>lo)&(a[:,0]<hi)&(a[:,1]>-1)&(a[:,1]<33)].T
        d=np.stack([x,y,np.ones(len(x))],axis=1)
        ok=np.ones(len(x),bool)
        for k in range(4):
            coeff=np.linalg.lstsq(d[ok],z[ok],rcond=None)[0]
            res=np.abs(z-d@coeff)
            ok=res<.14
        return dict(plane=coeff.tolist(),used=int(ok.sum()),p95_inlier_m=float(np.percentile(res[ok],95)))
    report={'west':fit(-9,20),'centre':fit(26,36),'east':fit(55,62)}
    report['roof_height_difference_at_mast_m']=report['west']['plane'][2]-cam[2]
    save_json('Results/roof_fit.json',report)
    print('Roof fit',report)
    return report

class Mesh:
    def __init__(self):
        self.verts=[];self.uv=[];self.faces=[]
    def quad(self,a,b,c,d,rect):
        x,y,w,h=rect
        idx=len(self.verts)
        self.verts.extend((a,b,c,d))
        self.uv.extend(((x,y),(x+w,y),(x+w,y+h),(x,y+h)))
        self.faces.extend(((idx,idx+1,idx+2),(idx,idx+2,idx+3)))
    def block(self,l,r,t,b,base,high,texture,side=None):
        def z(x,y):return high(x,y) if callable(high) else high
        top=[(x,y,z(x,y)) for x,y in ((l,t),(l,b),(r,b),(r,t))]
        self.quad(*top,texture)
        for i,p in enumerate(top):
            q=top[(i+1)%4]
            self.quad(q,p,(*p[:2],base),(*q[:2],base),side or texture)

def micaplex(glb):
    stats=roof_survey()
    def surface(key):
        a,b,d=stats[key]['plane']
        return lambda x,y:a*x+b*y+d
    west,centre,east=map(surface,['west','centre','east'])
    # One shared texture atlas. Lighting and shadows come from UE.
    rng=np.random.default_rng(160)
    atlas=np.zeros((2048,2048,3),np.uint8)
    rough=cv2.resize(rng.normal(0,2,(64,40)),(2048,1536),interpolation=cv2.INTER_CUBIC)
    fine=rng.normal(0,3,rough.shape)
    # Actual seam geometry supplies the ribs. Vary panel patina along the fall line.
    fall=cv2.resize(rng.normal(0,2.9,(8,447)),(2048,1536),interpolation=cv2.INTER_CUBIC)
    patina=cv2.resize(rng.normal(0,2.3,(1,56)),(2048,1536),interpolation=cv2.INTER_NEAREST)
    rim=np.exp(-np.minimum(np.arange(1536),np.arange(1536)[::-1])/68.)[:,None]
    atlas[:1536]=np.clip((rough+fine+fall+patina-rim*(12+abs(fall)*4))[:,:,None]+[177,175,169],0,255)
    atlas[1536:,:1024]=[176,172,166]
    for row in range(3):
        y=1540+row*168
        atlas[y:y+106,:1024]=[88,74,54]
        atlas[y+5:y+100,:1024]=[96,85,68]
        atlas[y+102:y+110,:1024]=[144,142,133]
        atlas[y:y+106,:1024:39]=[165,161,157]
    colors={'brim':[135,134,129],'shadow':[49,45,41],'trim':[191,190,182],'grey':[153,152,147],
            'glass':[79,66,55],'accent':[136,110,64],'grill':[78,77,74],'stone':[185,182,171]}
    patches={}
    for i,(k,col) in enumerate(colors.items()):
        y=1536+(i//4)*256;x=1024+(i%4)*256
        atlas[y:y+256,x:x+256]=col
        if k=='grill':atlas[y:y+256:8,x:x+256]=[145,143,135]
        patches[k]=(x+4,y+4,248,248)
    shell=Mesh()
    def part(l,r,t,b,base,high,color,side=None):
        shell.block(l,r,t,b,base,high,patches.get(color,color),patches.get(side,side))
    for l,r,t,b,fn in [(-10,22.3,-1.65,34.2,west),(22.3,48,-3.2,35.35,centre),(48,63.3,-3.2,35.35,east)]:
        part(l,r,t,b,-5,fn,(8,5,2028,1520),(6,1540,1010,496))
        # Metal ribs follow the measured pitch. Narrow standing seams and perimeter flashing.
        for j,y in enumerate(np.arange(t+.26,b,.65)):
            shell.quad((l,y,fn(l,y)+.005),(l,y+.037,fn(l,y)+.032),
                       (r,y+.037,fn(r,y)+.032),(r,y,fn(r,y)+.005),patches['brim'])
            shell.quad((l,y+.037,fn(l,y)+.032),(l,y+.048,fn(l,y)+.003),
                       (r,y+.048,fn(r,y)+.003),(r,y+.037,fn(r,y)+.032),patches['trim'])
        for y in [t,b]:
            for dz,w,col in [(-.26,.045,'shadow'),(-.04,.075,'brim'),(.052,.11,'trim')]:
                y0=y-w if y==t else y
                y1=y if y==t else y+w
                shell.quad((l,y0,fn(l,y)+dz),(l,y1,fn(l,y)+dz),(r,y1,fn(r,y)+dz),(r,y0,fn(r,y)+dz),patches[col])
                yp=y0 if y==t else y1
                shell.quad((l,yp,fn(l,y)+dz),(r,yp,fn(r,y)+dz),
                    (r,yp,fn(r,y)+dz-.18),(l,yp,fn(l,y)+dz-.18),patches[col])
        for x in (l,r):
            part(x-.065,x+.065,t,b,min(fn(x,t),fn(x,b))-.28,lambda X,Y:fn(X,Y)+.06,'trim','brim')
    # Raised mechanical penthouse and parapets resolved in the LAS profile.
    for x,y,w,h,z in [(38.2,13.3,10.5,7.7,15.48),(44,8.8,6.5,18.8,15.45),
                      (47.3,9,3.2,4,16.33),(50.5,15.1,3,11.5,15.42),
                      (48,-2,2.4,6,14.05),(50.6,27.2,2.2,6.1,14.18)]:
        part(x,x+w,y,y+h,10.95,z,'grey','stone')
        part(x-.08,x+w+.08,y-.08,y+h+.08,z-.12,z+.05,'trim')
        part(x+.23,x+w-.23,y+.23,y+h-.23,z+.05,z+.065,'grey')
    for y in np.arange(13.8,20,.87):
        part(38.1,38.22,y,y+.77,12.6,14.37,'brim','grill')
    for x,y in [(22.5,12.2),(22.5,13.4),(22.6,14.7),(29,1.5),(39,32.2),(-3,32.8)]:
        part(x-.4,x+.4,y-.41,y+.41,10.8,12.31,'trim','grey')
        part(x-.3,x+.3,y-.31,y+.31,12.31,12.33,'grill')
    from laboratory import facade
    atlas=facade(shell,atlas,patches)
    verts=np.array(shell.verts)@frame+cam*[1,1,0]
    return glb('micaplex.glb',verts,shell.faces,np.array(shell.uv)/[2048,4096],atlas)

def vegetation(glb):
    from park_audit import grid
    other,ground,roof=grid()
    def kernel(n):return cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(n,n))
    smooth=cv2.morphologyEx(other,cv2.MORPH_CLOSE,kernel(5))
    ground=cv2.dilate(ground,kernel(19))
    # Exclude buildings, power lines and single-return outliers.
    support=(ground>-80)&(smooth-ground>2.4)&(smooth-ground<32)&(cv2.dilate(roof,kernel(17))<-80)
    support=cv2.morphologyEx(support.astype('uint8'),cv2.MORPH_OPEN,kernel(7))
    surface=cv2.GaussianBlur(np.maximum(0,smooth-ground)*support,(15,15),2.5)
    tops=(surface>=cv2.dilate(surface,kernel(25)))&(surface>3.1)
    y,x=np.nonzero(tops)
    radius=cv2.distanceTransform(support,cv2.DIST_L2,5)
    mask=radius[y,x]>1.9
    x=x[mask];y=y[mask]
    from nearfield import make
    heights=surface[y,x]
    width=np.minimum(np.maximum(.92,radius[y,x]*.3125),np.minimum(heights*.39,4.5))
    return make(glb,cam,x,y,heights,width,ground[y,x],other)
