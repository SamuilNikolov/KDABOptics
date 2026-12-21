"""Site-specific synthetic pavement weathering on local USGS-ground geometry.
Work on the local texture only. Keep UVs, road positions, vehicles and paint layout.
"""
from campus import axes,rows
from audit_tiles import inspect
from hybrid_site import base,tiles,read_json,save_json
from pathlib import Path
import cv2,numpy as np,json,struct
cv2.setNumThreads(1)
out=Path(__file__).resolve().parent/'Results/Overnight/AisleStudy'
src=base/'MownLab/surface_campus.glb'
zone=np.s_[1280:2816,1280:2816]
def relief(original):
    rng=np.random.default_rng(57014)
    a=original[zone].astype('f')
    assert a.shape==(1536,1536,3)
    n=len(a)
    def field(k):
        return cv2.resize(rng.standard_normal((k,k),dtype='f'),(n,n),interpolation=cv2.INTER_CUBIC)
    v=(np.arange(n,dtype='f')-(n-1)*.5)*.125
    x=axes[0,0]*v[None,:]-axes[0,1]*v[:,None]
    y=axes[1,0]*v[None,:]-axes[1,1]*v[:,None]
    # Match the pavement polygons in campus.texture. Leave curbs and islands out.
    road=np.zeros((n,n),'uint8')
    def pixels(pts):
        return np.rint(((np.array(pts)@axes)*[8,-8]+(n-1)*.5)*16).astype('i')
    def poly(pts,k=255):cv2.fillPoly(road,[pixels(pts)],k,shift=4)
    for l,r,b,t in [(-28.5,65,-22.3,-15.1),(-14.6,65,-15.2,-9.1),(-12,30.1,-28.75,-22.1),
        (47.35,64.7,-28.75,-22.1),(-30,-21.7,-25,42.3),(-35,-16.65,5,30.1),(-17.6,38.3,37.1,45.),
        (-34.2,-21.8,-42,-23),(34.9,42.7,-42,-21)]:
        poly([(l,b),(r,b),(r,t),(l,t)])
    poly([(-42,-44.5),(-17,-44.3),(-22,-35),(-34,-35)])
    poly([(27,-44.35),(51,-44.3),(42.45,-35),(35,-35)])
    for u,w,r,h in [(20.58,-11.64,1.98,2.92),(-14.5,-24.9,2.4,2.8),(32.55,-26.2,2.27,2.89),(45,-26.25,1.85,2.88)]:
        t=np.linspace(0,2*np.pi,60)
        shape=lambda t:np.sign(t)*abs(t)**.47
        poly(np.c_[u+shape(np.cos(t))*(r+.24),w+shape(np.sin(t))*(h+.24)],0)
    keep=cv2.erode(road,np.ones((3,3),'u1'))
    d=cv2.distanceTransform(keep,cv2.DIST_L2,3)*.125
    weight=np.clip(d/.32,0,1)*np.clip((22.-np.ptp(a,axis=-1))/9,0,1)
    paint=np.clip((a[:,:,1]-114)/68,0,1)
    # Drainage along curbs, wheel paths, seam tar and aggregate bleaching.
    bleed=np.exp(-d/.42)*(13+4*field(87))
    lanes=field(13)*.21+field(45)*.045
    marks=np.zeros_like(x)
    for across,along,center,lower,upper in [(x,y,-25.9,-40,38),(y,x,-18.7,-23,64),(x,y,38.4,-39,-19)]:
        extent=np.clip(np.minimum(along-lower,upper-along)/4,0,1)
        for offset in (-2.28,-.76,.76,2.28):
            marks+=np.exp(-((across+lanes-center-offset)/.46)**2)*extent
    stain=np.zeros_like(road)
    for u,w,deg in rows():
        angle=np.deg2rad(deg)
        for sign in [-1,1]:
            if rng.random()>.68:continue
            p=[u,w]+np.array([np.cos(angle),np.sin(angle)])*sign*1.23+rng.normal(0,.22,2)
            q=tuple(np.rint(pixels([p])[0]/16).astype(int))
            cv2.ellipse(stain,q,(int(rng.integers(2,7)),int(rng.integers(2,5))),rng.uniform(0,180),0,360,int(rng.integers(45,225)),-1)
    spills=cv2.GaussianBlur(stain.astype('f'),(11,11),1.65)/9.
    joints=np.zeros_like(road)
    for start,end in [((-26,-35),(-26,21)),((-12,-20),(56,-20)),((39,-35),(39,-13))]:
        t=np.linspace(start,end,125)
        t+=rng.normal(0,.045,t.shape)
        cv2.polylines(joints,[pixels(t)],False,118,1,cv2.LINE_AA,4)
    for i in range(27):
        u,w,deg=list(rows())[int(rng.integers(len(list(rows()))))]
        p=np.array([u,w])
        t=p+np.cumsum(rng.normal(0,.12,(22,2))+rng.normal(0,.105,(1,2)),axis=0)
        cv2.polylines(joints,[pixels(t)],False,120,1,cv2.LINE_AA,4)
    age=np.clip(.54+field(33)*.19+field(140)*.084,.08,.98)
    shift=13+19*age+field(108)*2.9-bleed-marks*9.5-spills-joints*.11
    fade=-np.clip(6+age*22+marks*12+field(600)*8+field(n)*10,0,72)
    shift=shift*(1-paint)+fade*paint
    delta=weight[...,None]*(shift[...,None]+np.array([-1.,.6,2.3],dtype='f'))
    assert np.max(abs(delta[road==0]))==0
    return delta,weight,paint

def package(file,img):
    raw=src.read_bytes()
    size=struct.unpack_from('<I',raw,12)[0]
    g=json.loads(raw[20:20+size])
    assert g['images']==[dict(bufferView=3,mimeType='image/png')] and len(g['bufferViews'])==4
    info=g['bufferViews'][3]
    png=cv2.imencode('.png',img,[cv2.IMWRITE_PNG_COMPRESSION,2])[1].tobytes()
    info['byteLength']=len(png)
    block=raw[28+size:28+size+info['byteOffset']]+tiles.pad(png)
    g['buffers'][0]['byteLength']=len(block)
    hdr=tiles.pad(json.dumps(g,separators=(',',':')).encode(),b' ')
    file.write_bytes(struct.pack('<4sIIII',b'glTF',2,28+len(hdr)+len(block),len(hdr),0x4e4f534a)+hdr+struct.pack('<II',len(block),0x004e4942)+block)

def build():
    out.mkdir(exist_ok=True)
    p,tri,uv,texture,_=inspect(src)
    delta,weight,paint=relief(texture)
    records=[]
    for i,scale in enumerate([.68,1.18],1):
        f=out/f'aisle{i}.glb'
        adjusted=texture.copy()
        adjusted[zone]=np.rint(np.clip(texture[zone]+delta*scale,0,255)).astype('uint8')
        package(f,adjusted)
        q,t,v,tex,_=inspect(f)
        assert all(np.array_equal(a,b) for a,b in zip((p,tri,uv,adjusted),(q,t,v,tex)))
        change=(tex!=texture).any(-1)
        assert change.sum()==change[zone].sum() and not np.any(change[zone]&(weight==0))
        def mean(a,mask):return round(float(a[zone][:,:,1][mask].mean()),3)
        surface=(weight>.98)&(paint<.1)
        lines=(weight>.98)&(paint>.8)
        records.append(dict(id=i,modified=int(change.sum()),pavement=[mean(a,surface) for a in (texture,tex)],
            lines=[mean(a,lines) for a in (texture,tex)],triangles=len(t),same_geometry=True))
    save_json(out/'proof.json',records)
    print(records)
if __name__=='__main__':build()
