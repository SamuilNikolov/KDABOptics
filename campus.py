"""Ground albedo for the immediate 512 m around the optical station.
Original elevation facets are retained. Extract road shapes from USGS lidar
intensity and add surveyed-layout approximations in the MicaPlex local frame.
"""
from sitegeo import *
from detail import cam,frame
from campus_scan import layers
from registration import extent,xy
import cv2

GRID=4096
PITCH=.125
half=GRID*PITCH/2
axes=frame[:2,:2]
def local(p):
    return np.asarray(p)@axes+cam[:2]
def indices(p):
    return np.rint((np.asarray(p)*[8,-8]+2047.5)*16).astype('i')
def lot(p):
    return indices(np.asarray(p)@axes)
def rows():
    # centre of each stall, and direction from stall to aisle
    for a,n,y,angle in [(-14.6,12,-11.9,-90),(22.9,15,-11.9,-90),(-11.9,15,-25.4,90),(47.5,6,-25.4,90)]:
        for i in range(n):yield (a+(i+.5)*2.7,y,angle)
    for x,angle in [(-19.62,180),(-32.1,0)]:
        for i in range(9):yield (x,6.46+i*2.72,angle)

def ortho(rgb):
    corners=np.float32([[0,0],[GRID,0],[GRID,GRID],[0,GRID]])
    loc=cam[:2]+(corners-2047.5)*[PITCH,-PITCH]
    uv=xy(llh(np.column_stack((loc,np.zeros(4)))),extent)
    return cv2.warpPerspective(rgb,cv2.getPerspectiveTransform(np.float32(uv),corners),(GRID,GRID),flags=cv2.INTER_CUBIC)

def patches():
    # Segment pavement by lidar reflectance, independent of colour and shadows.
    intensity,d,h,roof=layers()
    kernel=lambda r:cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*r+1,2*r+1))
    road=((d>.035)&(intensity<22400)).astype('uint8')
    road=cv2.morphologyEx(road,cv2.MORPH_CLOSE,kernel(3))
    road=cv2.morphologyEx(road,cv2.MORPH_OPEN,kernel(4))
    # Remove isolated patches from roofs/canopies, retain broad paved areas.
    n,ids,stats,_=cv2.connectedComponentsWithStats(road)
    valid=stats[:,4]>880
    valid[0]=False
    road=valid[ids].astype(np.uint8)
    road=cv2.morphologyEx(road,cv2.MORPH_CLOSE,kernel(6))
    road[cv2.dilate(roof,kernel(3))>0]=0
    canopy=cv2.dilate((h>2.2).astype('f'),kernel(3))
    road[cv2.GaussianBlur(canopy,(31,31),6.)>.31]=0
    road=cv2.morphologyEx(road,cv2.MORPH_OPEN,kernel(4))
    n,ids,stats,_=cv2.connectedComponentsWithStats(road)
    valid=stats[:,4]>1700
    valid[0]=False
    road=valid[ids].astype(np.uint8)
    # Bright road returns are useful for markings, but missing returns and
    # large saturated areas such as parked vehicles should not become paint.
    centre=cv2.erode(road,kernel(3))
    paint=np.clip((intensity-22700)/11700,0,1)*centre*(d>.12)
    coarse=cv2.GaussianBlur(paint,(13,13),2.6)
    paint*=np.clip((.72-coarse)*2.4,0,1)
    tone=cv2.GaussianBlur(np.where(intensity>0,intensity,30000),(9,9),1.9)
    # Keep measured ground texture for grassy infield without scanline banding.
    tv=np.clip((tone-31800)/4300.,-1.7,1.5)
    grass=cv2.GaussianBlur(tv,(33,33),7.)*.5+.5*tv
    return road,paint,tone,grass

def texture(rgb,region=None):
    if not (ROOT/'Results/parking.npz').exists():
        from campus_scan import prepare
        prepare()
    raw=ortho(rgb)
    if region:
        region.sample(raw,cam[:2]+np.array([.5*PITCH-half,half-.5*PITCH]),[PITCH,0],[0,-PITCH])
    road,paint,tone,veg=patches()
    rng=np.random.default_rng(681)
    def expand(im):
        return cv2.resize(im,(GRID,GRID),interpolation=cv2.INTER_LINEAR)
    def field(n):
        return cv2.resize(rng.standard_normal((n,n),dtype=np.float32),(GRID,GRID),interpolation=cv2.INTER_CUBIC)
    grain=field(GRID)*6.7+field(1170)*4.1+field(367)*3.6
    lum=cv2.cvtColor(raw,cv2.COLOR_BGR2GRAY).astype('f')
    # Replace source shadows and ghost vehicles in the close region.
    light=grain*1.12+field(76)*5+field(15)*6+expand(veg)*8
    light+=np.clip(lum-151,-24,30)*.32
    light+=((np.arange(GRID)//26)%2).astype('f')*2.8
    canvas=np.empty_like(raw)
    for i,base in enumerate([90,128,124]):
        canvas[:,:,i]=np.clip(light+base,0,255)
    del light,lum
    def blend(col,mask,noise=None):
        a=mask.astype('f')/255 if mask.dtype==np.uint8 else mask
        for j,val in enumerate(col):
            q=val if noise is None else val+noise
            canvas[:,:,j]=np.clip(canvas[:,:,j]*(1-a)+q*a,0,255)
    # Reflectance gives surface boundaries. BGR colours are visual proxies.
    m=expand(road*255)
    m=cv2.GaussianBlur(m,(9,9),1.55)
    m=np.clip((m.astype('f')-68)/125,0,1)
    asphalt=expand(np.clip((tone-6700)/500,-4,23))+grain*.78
    blend([91,91,93],m,asphalt)
    blend([211,218,221],expand(paint)*.94,grain)
    del asphalt,m,paint
    buf=np.zeros((GRID,GRID),np.uint8)
    def line(points,width,val=255,system=lot):
        cv2.polylines(buf,[system(points)],False,val,max(1,round(width/PITCH)),cv2.LINE_AA,4)
    def poly(points,val=255,system=lot):
        cv2.fillPoly(buf,[system(points)],val,cv2.LINE_AA,4)
    def rect(l,r,a,b,val=255):
        poly([(l,a),(r,a),(r,b),(l,b)],val)
    def flush(col,noise=grain):
        blend(col,buf,noise)
        buf.fill(0)
    # The sparse class-2 edge under each eave used to leave fragments of
    # turf across the storage doorways. Join adjacent paved aisles to the
    # fitted footprints, leaving a separate concrete sill along each edge.
    from park_roofs import parcels
    yards=[]
    def yard(q):return indices(base+np.asarray(q)@mat)
    for idx,_,center,dim,mat,*_ in parcels():
        if idx not in (1,2,3,4,5,6,10):continue
        x,y=dim*.5
        base=center-cam[:2]
        inset=3.5 if idx==4 else 6.15
        poly([(-x-3,-y-inset),(x+3,-y-inset),(x+3,y+inset),(-x-3,y+inset)],system=yard)
        yards.append((base,mat,x,y,idx))
    flush([89,90,92],grain*.91+field(155)*2.3)
    for base,mat,x,y,idx in yards:
        for side in [-1,1]:
            y0=y*side
            line([(-x,y0),(x,y0)],2.5 if idx!=4 else 4.,system=yard)
    flush([153,159,162])
    for base,mat,x,y,idx in yards:
        for side in [-1,1]:
            y0=y*side
            for x0 in np.arange(-x,x,3.15):
                line([(x0,y0),(x0,y0+side*(2 if idx==4 else 1.25))],.1,system=yard)
    flush([105,108,111])
    # Roof overhang, sidewalks, apron and the diagonal access street.
    rect(-15,67,-9.1,37.)
    rect(-19.,65.8,-30.4,-28.4)
    rect(-16.8,-13.7,0,54)
    rect(-36,-34,3,45)
    line([(-108,-40.5),(-29,-39),(16,-38.6),(68,-38.)],1.37)
    flush([161,170,174])
    # Source changes pavement on the approach. Prefer the sensed boundaries.
    # On this street in the lot frame the measured two-lane centre is y=-47.
    for j in range(-15,67,2):
        line([(j,-9),(j,-3.2)],.07)
    for j in range(1,50,2):
        line([(-16.8,j),(-13.7,j)],.07)
    for j in range(-106,68,2):
        y=-38.81+j*.014
        line([(j,y-.72),(j,y+.72)],.07)
    line([(-15,-6.5),(65,-6.5)],.065)
    flush([122,129,133])
    rect(-28.5,65,-22.3,-15.1)
    rect(-14.6,65,-15.2,-9.1)
    rect(-12,30.1,-28.75,-22.1)
    rect(47.35,64.7,-28.75,-22.1)
    rect(-30,-21.7,-25,42.3)
    rect(-35,-16.65,5,30.1)
    rect(-17.6,38.3,37.1,45.)
    rect(-34.2,-21.8,-42,-23)
    rect(34.9,42.7,-42,-21)
    poly([(-42,-44.5),(-17,-44.3),(-22,-35),(-34,-35)])
    poly([(27,-44.35),(51,-44.3),(42.45,-35),(35,-35)])
    flush([83,84,86],grain*.79+field(130)*2.5)
    # Small landscaped islands have a continuous concrete curb.
    islands=[(20.58,-11.64,1.98,2.92),(-14.5,-24.9,2.4,2.8),(32.55,-26.2,2.27,2.89),(45,-26.25,1.85,2.88)]
    for pad,color in [(.24,[162,167,171]),(0,[62,96,89])]:
        for x,y,w,h in islands:
            t=np.linspace(0,2*np.pi,60)
            poly(np.c_[x+np.sign(c(t))*abs(c(t))**.47*(w+pad),y+np.sign(s(t))*abs(s(t))**.47*(h+pad)])
        flush(color)
    # Four groups of parking stripes, west aisle and stop bars.
    for x,y,ang in rows():
        a=np.deg2rad(ang)
        f=np.array([c(a),s(a)])
        r=np.array([-s(a),c(a)])
        for side in [-1,1]:
            start=np.array([x,y])+1.35*side*r
            line([start-2.82*f,start+2.83*f],.102)
    for a,b in [(-34,-22),(35,42.4)]:
        for line_y in [-32.83,-30.93]:
            line([(a,line_y),(b,line_y)],.31)
    for x in [-17.2,-15.65]:
        line([(x,-22),(x,-15.2)],.26)
        line([(x,37.1),(x,45.)],.26)
    for x in (56.48,61.86):
        for j in range(2,7):line([(x-1,-14.6+j*.78),(x+1,-15.38+j*.78)],.103)
    line([(-27,-41),(-27,-32),(-28.75,-27),(-30,-32),(-30,-41)],.165)
    for j in range(6):line([(-30,-41+j*1.3),(-27,-39+j*1.3)],.14)
    flush([196,203,207],grain*1.45)
    for x in (53.9,59.3):
        rect(x-.82,x+.82,-14.6,-13.03)
    flush([167,90,33])
    for x in (53.9,59.3):
        t=np.linspace(.2,5.45,25)
        line(np.c_[x-.12+c(t)*.38,-13.68+s(t)*.38],.105)
        line([(x-.16,-14.4),(x,-13.84),(x+.37,-13.84),(x+.57,-13.41)],.11)
    flush([221,224,223])
    for offset in (-.16,.16):
        line([(-154,-49.4+offset),(-20,-47+offset),(42,-46.6+offset),(66,-46+offset)],.125)
    line([(38,-41.95),(38,-31.35),(38,-22.3)],.13)
    flush([49,175,225])
    # Feather the transition back to the source texture before tile boundaries.
    x=np.abs(np.arange(GRID,dtype='f')-2047.5)*PITCH
    a=np.clip((221-np.maximum(x[:,None],x[None,:]))/37,0,1)
    for j in range(3):canvas[:,:,j]=np.clip(raw[:,:,j]*(1-a)+canvas[:,:,j]*a,0,255)
    return canvas

class Campus:
    def __init__(self):
        self.parts=[]
    def allocate(self,pts,faces):
        p=pts[faces,:2].mean(axis=1)
        inside=np.max(abs(p-cam[:2]),axis=1)<235
        if np.any(inside):self.parts.append(pts[faces[inside]])
        return faces[~inside]
    def bake(self,glb,rgb,region=None):
        p,idx=np.unique(np.vstack(self.parts).reshape(-1,3),axis=0,return_inverse=True)
        uv=(p[:,:2]-cam[:2])*[1,-1]/(GRID*PITCH)+.5
        assert uv.min()>0 and uv.max()<1
        tex=texture(rgb,region)
        print('Campus ground',len(idx)//3,'triangles',flush=True)
        return glb('surface_campus.glb',p,idx.reshape(-1,3),uv,tex)
if __name__=='__main__':
    from tiles import rgb
    im=texture(rgb)
    for name,sample in [('CampusWide',cv2.resize(im,(1280,1280),interpolation=cv2.INTER_AREA)),('CampusNear',im[1424:2592,1440:2800])]:
        cv2.imencode('.png',sample)[1].tofile(ROOT/f'Results/{name}.png')
