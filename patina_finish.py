"""Panel-scale age, replacement sheets and weather streaks. Illustrative finishes only.
All local lidar geometry, UVs, signs and locations stay unchanged. No online assets.
"""
from hybrid_site import base,tiles,save_json,read_json
from audit_tiles import inspect
from roof_finish_lab import material
from pathlib import Path
import cv2,numpy as np,json,struct
cv2.setNumThreads(1)
src=base/'ParkLab/park.glb'
out=Path(__file__).resolve().parent/'Results/Overnight/PatinaStudy'
rng=np.random.default_rng(81227)

def modify(rgb,rough,x,y,w,h,width,depth,k,downslope):
    # Work on each mapped roof face in metres, not screen pixels.
    b=rgb[y+8:y+h-8,x+8:x+w-8].astype('f')
    a=rough[y+8:y+h-8,x+8:x+w-8].astype('f')
    h,w=b.shape[:2]
    s=np.linspace(0,width,w,dtype='f')[None,:]
    t=np.linspace(0,1,h,dtype='f')[:,None]
    if not downslope:t=1-t
    def field(rows,cols):
        return cv2.resize(rng.standard_normal((rows,cols),dtype='f'),(w,h),interpolation=cv2.INTER_CUBIC)
    tone=[-8,-7,14,13,-18,-20,6,7,-28,19,-7][k]
    pitch=.78 if k in (0,1,2,3,10) else .92
    strip=np.floor((s-.18)/pitch).astype(int)+1
    n=int(strip.max())+1
    # Larger patches visible at oblique angles. No assumed sun direction.
    replacement=np.zeros(n,'f')
    for _ in range(max(1,int(width/22))):
        i=int(rng.integers(1,n))
        replacement[i:i+int(rng.integers(1,5))]=rng.uniform(14,37)
    groups=field(2,max(3,round(width/8)))
    patina=np.clip(.26+.24*groups+.085*field(6,round(width))+.18*t*t,0,1)
    drain=np.maximum(0,field(3,max(4,round(width*.62)))-.65)
    drip=drain*(5+13*t)+np.exp(-depth*(1-t)/.28)*13
    delta=tone+replacement[strip]+groups*5+7*field(2,round(width*1.25))-patina*27+6-drip
    tint=patina[...,None]*np.array([-8,-2,6],'f')
    vals=np.clip(b+delta[...,None]+tint,27,241).astype(np.uint8)
    coat=np.clip(a+patina*36-.85*replacement[strip]+drip*.5,105,239).astype(np.uint8)
    for dest,v in ((rgb,vals),(rough,coat)):
        dest[y:y+h+16,x:x+w+16]=cv2.copyMakeBorder(v,8,8,8,8,cv2.BORDER_REPLICATE)

def build():
    out.mkdir(exist_ok=True)
    p,f,uv,tex,_=inspect(src)
    raw=src.read_bytes()
    n=struct.unpack_from('<I',raw,12)[0]
    desc=json.loads(raw[20:20+n])
    info=desc['bufferViews'][desc['images'][1]['bufferView']]
    offset=28+n+info['byteOffset']
    rough=cv2.imdecode(np.frombuffer(raw,np.uint8,info['byteLength'],offset),1)[:,:,1].copy()
    result=tex.copy()
    coords=uv.reshape(-1,4,2)*4096
    faces=p.reshape(-1,4,3)
    ids=np.flatnonzero((coords[:,0,0]>2048)&(coords[:,0,1]<2816))
    assert len(ids)==11
    for k,j in enumerate(ids):
        a,b,c,d=faces[j]
        assert np.allclose(coords[j,0],[2056,8+256*k])
        modify(result,rough,2048,256*k,2048,256,np.linalg.norm(c-b),np.linalg.norm(a-b),k,b[2]<a[2])
    # Slightly lighter recessed door panels with differing service ages.
    for k in range(8):
        x=2048+512*(k%4)
        y=2816+512*(k//4)
        q=result[y:y+512,x:x+512]
        stain=cv2.resize(rng.standard_normal((3,22),dtype='f'),(512,512),interpolation=cv2.INTER_CUBIC)
        q[:]=np.clip(q.astype('f')+(stain*8+[13,6,37,-18,21,26,-12,5][k])[...,None],19,242)
    assert np.array_equal(result[:,:2048],tex[:,:2048])
    prev=tiles.out
    try:
        tiles.out=out
        tiles.glb('park.glb',p,f,uv,result)
        material(out/'park.glb',rough)
    finally:tiles.out=prev
    q,g,v,img,_=inspect(out/'park.glb')
    assert all(np.array_equal(a,b) for a,b in [(p,q),(f,g),(v,uv),(img,result)])
    record=dict(unchanged_geometry=True,unchanged_uvs=True,triangles=len(f),panels=8,roofs=11,
                modified=int(np.count_nonzero(np.any(result!=tex,axis=2))))
    save_json(out/'proof.json',record)
    print(record)
if __name__=='__main__':build()
