"""Blend cached USGS imagery and local EPT reflectance on the original DEM.
The polygon and 16/34 centreline were digitized from these local layers.
Paved boundaries, surface wear and paint are synthetic visual approximations.
"""
from field_scan import W,H,layers
from sitegeo import ROOT,np,llh,save_json
from registration import extent,xy
import cv2

# ENU metres. Crosswind axis fitted to local threshold and centre stripe returns.
start=np.array([166.1,1216.7])
forward=np.array([.38805,-np.sqrt(1-.38805**2)])
right=np.array([forward[1],-forward[0]])
length=1828.8
# Approximate airport perimeter in FieldRGB preview pixels.
boundary=np.array([(4,870),(286,741),(579,546),(616,480),(620,372),(679,352),(770,254),
 (725,38),(839,1),(955,195),(1045,335),(1297,232),(1349,370),(1334,427),
 (1222,532),(1246,734),(1240,848),(1174,873),(813,842),(710,777),(620,745),
 (495,810),(230,942),(6,975)],float)
def save(name,im):
    cv2.imencode('.png',im)[1].tofile(ROOT/f'Results/{name}.png')

def observed(rgb):
    # One metre working cells. Median return spacing away from campus is
    # several metres, so infer only broad surface classes here.
    corners=np.float32([[0,0],[W,0],[W,H],[0,H]])
    loc=(corners+.5-[W/2,H/2])*[1,-1]
    uv=xy(llh(np.column_stack([loc,np.zeros(4)])),extent)
    ortho=cv2.warpPerspective(rgb,cv2.getPerspectiveTransform(uv.astype('f'),corners),(W,H),flags=cv2.INTER_CUBIC)
    with np.load(layers) as d:
        val=d['reflectance'].astype('f')
        confidence=d['confidence']
    roi=np.zeros((H,W),'uint8')
    cv2.fillPoly(roi,[np.rint(boundary*W/1536).astype('i')],255)
    roi[:76]=0;roi[-76:]=0;roi[:,:76]=0;roi[:,-76:]=0
    distance=cv2.distanceTransform(roi,cv2.DIST_L2,5)
    taper=np.clip((distance-14)/54,0,1)
    # South flight lines use a visibly different return gain. Remove broad
    # gain variation before fusing with the independent colour reference.
    canvas=ortho.astype('f')
    b,g,r=cv2.split(canvas)
    spread=np.maximum(r,g)-b
    gray=cv2.cvtColor(ortho,cv2.COLOR_BGR2GRAY).astype('f')
    local=cv2.resize(cv2.dilate(cv2.resize(val,(W//8,H//8),interpolation=cv2.INTER_AREA),
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(21,21))),(W,H),interpolation=cv2.INTER_LINEAR)
    reflection=(val/np.maximum(local,27000)).clip(.05,1.15)
    color=((28-spread)/13).clip(0,1)
    paved=(.68*color+.32*np.clip((.87-reflection)*3.8,0,1)>.53)&(gray>85)
    # Close bright paint interruptions without bridging parallel lanes.
    def k(n):return cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(n,n))
    paved=cv2.morphologyEx(paved.astype('uint8'),cv2.MORPH_CLOSE,k(7))
    paved=cv2.morphologyEx(paved,cv2.MORPH_OPEN,k(5))
    _,labels,stats,_=cv2.connectedComponentsWithStats(paved)
    keep=stats[:,4]>500
    keep[0]=False
    paved=keep[labels].astype('uint8')
    paved=cv2.morphologyEx(paved,cv2.MORPH_CLOSE,k(9))
    blend=cv2.GaussianBlur(paved.astype('f'),(7,7),1.08)
    blend=np.clip((blend-.27)/.46,0,1)
    clean=blend*((gray-70)/52).clip(0,1)*.91
    returns=cv2.GaussianBlur(reflection,(5,5),1.)
    clean*=np.where(confidence>8,1.,.35)
    # Pale apron concrete and darker asphalt tones. No raw intensity is
    # interpreted as scene radiance.
    value=125+.58*(gray-160)+34*(returns-.56).clip(-.45,.45)
    grass=np.clip((spread-21)/14,0,1)*(1-clean)*.68
    for i,bias in enumerate([-2,0,3]):
        base=canvas[:,:,i]
        pasture=(gray+[-29,4,-2][i]+10*(returns-.78))
        base[:]=base*(1-grass)+pasture*grass
        base[:]=base*(1-clean)+(value+bias)*clean
    save('FieldMask',cv2.resize(np.stack([taper*112,blend*taper*240,reflection*taper*220],2).astype('uint8'),(1536,1152),interpolation=cv2.INTER_AREA))
    return canvas.clip(0,255).astype('uint8'),taper,blend

def pixel(q):
    return np.rint((np.asarray(q)*[2,-2]+[W-.5,H-.5])*16).astype('i')

def markings(img):
    from pavement import GLYPHS
    glyphs={**GLYPHS,'1':[[(.25,.76),(.68,1),(.68,0)]],
        '6':[[(1,.96),(0,1),(0,0),(1,0),(1,.5),(0,.5)]],
        '3':[[(0,1),(1,1),(1,0),(0,0)],[(.22,.5),(1,.5)]],
        '4':[[(0,1),(0,.38),(1,.38)],[(.83,1),(.83,0)]]}
    def pos(x,y):return start+x*forward+y*right
    def path(q,col,w):
        cv2.polylines(img,[pixel([pos(*p) for p in q])],False,col,max(1,round(2*w)),cv2.LINE_AA,4)
    def rect(x,y,a,b,col):
        cv2.fillConvexPoly(img,pixel([pos(x,y),pos(a,y),pos(a,b),pos(x,b)]),col,cv2.LINE_AA,4)
    white=(216,218,222)
    yellow=(36,170,221)
    # Close fragmented apron junctions and draw continuous eased returns,
    # including the two terminal curves near the 34 threshold.
    feeders=[]
    for side,lateral,first,last,width in [(1,126.,13,1816,21),(-1,-122.,780,1816,13)]:
        rad=37.
        q=[(first,0),(first,lateral-side*rad)]
        arc=np.linspace(0,np.pi/2,34)
        for a in arc:
            q.append((first+rad*(1-np.cos(a)),lateral+side*rad*(np.sin(a)-1)))
        for a in arc:
            q.append((last-rad+rad*np.sin(a),lateral+side*rad*(np.cos(a)-1)))
        q.extend([(last,lateral-side*rad),(last,0)])
        # East taxi route joins the existing apron in the north.
        if side<0:q=q[len(arc)+1:]  # Keep only the final tangent point of the first arc.
        feeders.append((q,width))
        for offset in ([165,575,788,1104,1286,1408,1725] if side>0 else [1110,1286,1408,1725]):
            feeders.append(([(offset,0),(offset,lateral)],15 if offset!=1408 else 12))
    for i,(q,width) in enumerate(feeders):
        path(q,(117,117,118),width+1.5)
        path(q,(134,135,138),width)
        path(q,(125,126,128),width*.42)
    for q,width in feeders:
        path(q,(75,74,69),.92)
        path(q,yellow,.32)
        for x,y in (q[0],q[-1]):
            if y:continue
            sign=1 if max(t for s,t in q)>0 else -1
            for dy in [-.5,.5]:
                path([(x-width*.47,sign*53+dy),(x+width*.47,sign*53+dy)],yellow,.4)
    # Asphalt, alternating paving bands and joint wear. 07L and 07R
    # retain priority where other runway tiles own the intersection.
    for i in range(-6,6):
        v=128+int(4*np.cos(i*1.8))
        rect(0,3.81*i,length,3.81*(i+1),(v-2,v,v+4))
        path([(0,3.81*i),(length,3.81*i)],(112,116,120),.2)
    for s in (-1,1):
        for a,b in [(29,135),(182,546),(596,736),(861,897),(1014,1082),(1142,1260),(1320,1420),(1512,1695),(1735,1797)]:
            path([(a,22.3*s),(b,22.3*s)],white,.76)
    for end,d,label in [(0,1,'16'),(length,-1,'34')]:
        def stripe(x1,y1,x2,y2,col=white):
            rect(end+d*x1,d*y1,end+d*x2,d*y2,col)
        stripe(-61,-22.86,0,22.86,(91,94,96))
        for x in (1,31):
            path([(end-d*(x+20),-19),(end-d*x,0),(end-d*(x+20),19)],yellow,1.1)
        for side in (-1,1):
            for i in range(6):
                a=side*(1.86+3.52*i)
                stripe(5,a,50.8,a+side*1.72)
            stripe(304.8,side*11,350.52,side*17)
        stripe(-2.3,-22.86,0,22.86)
        for j,char in enumerate(label):
            for stroke in glyphs[char]:
                points=[(end+d*(65+18*y),d*((x-.5)*8-5.5+11*j)) for x,y in stroke]
                path(points,white,1.85)
    for x in np.arange(98.,length-102.,60.96):
        path([(x,0),(min(x+36.6,length-96),0)],white,.88)
    rng=np.random.default_rng(412)
    for d,end in [(1,0),(-1,length)]:
        for _ in range(66):
            x=end+d*rng.normal(340,76)
            y=rng.choice([-1,1])*rng.normal(3.2,1.1)
            v=int(rng.integers(90,119))
            path([(x,y),(x+d*rng.uniform(6,109),y+rng.normal(0,.22))],(v-2,v,v+1),.18)

class Field:
    def __init__(self,rgb):
        texture,taper,paved=observed(rgb)
        self.tex=cv2.resize(texture,(2*W,2*H),interpolation=cv2.INTER_CUBIC)
        self.mask=cv2.resize(np.uint8(taper*255),(2*W,2*H))
        markings(self.tex)
        rng=np.random.default_rng(635)
        # Stable global microtexture across adjacent terrain sectors.
        for top in range(0,2*H,128):
            ix=np.s_[top:top+128,:]
            row=self.tex[ix]
            y=H-.5-np.arange(top,top+128,dtype='f')[:,None]
            x=np.arange(W*2,dtype='f')[None,:]+.5-W
            grass=1-cv2.resize(paved[top//2:top//2+64],(2*W,128))
            stripe=grass*(3.3*np.sin((.908*y-.419*x)*.23)+2.7*np.sin((.908*y-.419*x)*.115))
            tex=rng.standard_normal(row.shape[:2],dtype=np.float32)*5.1+stripe
            for i in range(3):
                row[:,:,i]=np.clip(row[:,:,i]+tex,0,255)
        save('FieldReconstruction',cv2.resize(self.tex,(1536,1152),interpolation=cv2.INTER_AREA))
        self.sections={}
    def allocate(self,pts,faces):
        mid=pts[faces,:2].mean(1)
        ok=(abs(mid[:,0])<1990)&(abs(mid[:,1])<1478)
        for x in (-1,1):
            for y in (-1,1):
                sel=ok&(mid[:,0]*x>0)&(mid[:,1]*y>0)
                if sel.any():self.sections.setdefault((x,y),[]).append(pts[faces[sel]])
        return faces[~ok]
    def sample(self,img,start,col,row):
        # Query by pixel centres in ENU even when the destination is rotated.
        mat=np.vstack([col,row,start]).T*np.array([[2],[-2]])
        mat[:,2]+=[W-.5,H-.5]
        flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP
        size=img.shape[1::-1]
        projected=cv2.warpAffine(self.tex,mat,size,flags=flags)
        mask=cv2.warpAffine(self.mask,mat,size,flags=flags)
        a=mask.astype('f')/255
        for i in range(3):
            img[:,:,i]=np.rint(projected[:,:,i]*a+img[:,:,i]*(1-a)).astype('uint8')
        return img
    def bake(self,glb,rgb):
        import apron
        detail=apron.allocate(self.sections)
        meta=[]
        for (i,j),sets in sorted(self.sections.items()):
            p,idx=np.unique(np.vstack(sets).reshape(-1,3),axis=0,return_inverse=True)
            center=np.array([992*i,736*j])
            uv=(p[:,:2]-center)*[2/W,-2/H]+.5
            assert uv.min()>0 and uv.max()<1
            corners=np.float32([[0,0],[W,0],[W,H],[0,H]])
            en=center+(corners+.5-[W/2,H/2])*[.5,-.5]
            texcoords=xy(llh(np.column_stack([en,np.zeros(4)])),extent)
            img=cv2.warpPerspective(rgb,cv2.getPerspectiveTransform(texcoords.astype('f'),corners),(W,H),flags=cv2.INTER_CUBIC)
            tex=self.sample(img,en[0],[.5,0],[0,-.5])
            name='surface_field_'+('E' if i>0 else 'W')+('N' if j>0 else 'S')+'.glb'
            meta.append(dict(file=name,center=center.tolist(),shape=[H,W],pitch=.5,faces=len(idx)//3))
            yield glb(name,p,idx.reshape(-1,3),uv,tex)
            if (i,j) in [(-1,1),(1,-1)]:
                key='pier' if i<0 else 'south'
                yield from apron.bake(tex,center,glb,{key:detail[key]},meta)
        save_json('Results/field_tiles.json',meta)
if __name__=='__main__':
    from tiles import rgb
    Field(rgb)
