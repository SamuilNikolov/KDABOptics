"""Low-contrast grass finishing on local airfield textures and an optional short tuft layer.
The colors follow the local imagery. Cutting passes and tuft positions are synthetic.
Every texture change is restricted to a green mask. No edits to streamed tiles."""
from meadow_lab import base,tiles,inspect,read_json,save_json,np,cv2,eye,reject_lanes
from pathlib import Path
import json,struct
cv2.setNumThreads(1)
out=base/'MownLab'
qa=Path('Results/Overnight')
rw=np.array([.90794645,.41908620],'f')
rng=np.random.default_rng(187465)
noise=rng.standard_normal((1024,1024),dtype='f')
def field(x,y):
    return cv2.remap(noise,x.astype('f',copy=False),y.astype('f',copy=False),cv2.INTER_LINEAR,borderMode=cv2.BORDER_WRAP)
def mask_for(img):
    b,g,r=cv2.split(img.astype('int16'))
    mask=((g-b>16)&(r-b>8)&(r-g<13)&(g>73)&(g<205)).astype('uint8')
    # Taper to zero near non-grass boundaries to spare the paint, paved shoulders and roofs.
    return np.clip((cv2.distanceTransform(mask,cv2.DIST_L2,3)-1.4)*.30,0,1)
def mapping(p,uv):
    matrix=np.column_stack([uv,np.ones(len(p))])
    c=np.linalg.lstsq(matrix,p[:,:2],rcond=None)[0]
    assert np.max(abs(matrix@c-p[:,:2]))<.0004
    return c
def revise(path,im):
    data=path.read_bytes()
    n=struct.unpack_from('<I',data,12)[0]
    doc=json.loads(data[20:20+n])
    img,=doc['images']
    view=doc['bufferViews'][img['bufferView']]
    assert img['bufferView']==len(doc['bufferViews'])-1
    blob=data[28+n:28+n+view['byteOffset']]
    png=cv2.imencode('.png',im,[cv2.IMWRITE_PNG_COMPRESSION,1])[1].tobytes()
    img['mimeType']='image/png'
    view['byteLength']=len(png)
    blob+=tiles.pad(png)
    doc['buffers'][0]['byteLength']=len(blob)
    header=tiles.pad(json.dumps(doc,separators=(',',':')).encode(),b' ')
    result=struct.pack('<4sIIII',b'glTF',2,28+len(header)+len(blob),len(header),0x4e4f534a)+header+struct.pack('<II',len(blob),0x004e4942)+blob
    (out/path.name).write_bytes(result)
def finish(img,c):
    h,w=img.shape[:2]
    raw=mask_for(img)
    final=img.copy()
    # Coordinates are local metres, shared across overlapping image fragments.
    u=(np.arange(w,dtype='f')[None,:]+.5)/w
    for j in range(0,h,128):
        s=slice(j,min(j+128,h))
        v=(np.arange(j,s.stop,dtype='f')[:,None]+.5)/h
        x=c[0,0]*u+c[1,0]*v+c[2,0]
        y=c[0,1]*u+c[1,1]*v+c[2,1]
        along=rw[0]*x+rw[1]*y
        cross=rw[0]*y-rw[1]*x
        # Mower swaths merge unevenly as adjacent passes age. A slight
        # displacement keeps the shoulders from appearing machine ruled.
        bow=.20*field(along*.024,cross*.015)+.58*np.sin(along*.011)
        t=(cross+bow)/4.12
        edge=abs(t-np.round(t))
        line=np.tanh(2.9*np.sin(t*np.pi))
        swath=.027*line+.025*(np.exp(-edge*edge*170.)-.136)
        pressure=np.clip(.73+.5*field(along*.019-32,cross*.027+91),0,1)
        dry=field(x*.074,y*.072)
        clover=field(.71*x,.63*y)
        stubble=field(2.7*along,3.1*cross)
        grain=field(along*.27,cross*1.82)
        delta=swath*pressure+.018*dry+.031*clover+.047*stubble+.019*grain
        fade=np.clip((1250.-np.hypot(x-eye[0],y-eye[1]))/240.,0,1)
        change=raw[s]*fade
        tint=(6.*dry+1.6*clover)*change
        gain=1.+np.clip(delta,-.15,.15)*change
        for k,bias in enumerate((-.47,-.14,.58)):
            final[s,:,k]=np.rint(np.clip(img[s,:,k]*gain+tint*bias,0,255))
    assert np.array_equal(img[raw==0],final[raw==0])
    return final
def surface(k):
    path=base/k
    p,f,uv,img,_=inspect(path)
    c=mapping(p,uv).astype('f')
    mod=finish(img,c)
    revise(path,mod)
    q,g,v,tex,_=inspect(out/path.name)
    assert all(np.array_equal(a,b) for a,b in [(p,q),(f,g),(uv,v),(tex,mod)])
    diff=cv2.absdiff(img,mod)
    total=int((diff.max(2)>0).sum())
    print(path.name,total,int(diff.max()),flush=True)
    if path.stem=='surface_07L_5':
        # Keep a local unmodified control next to the same patch after the finish.
        blocks=cv2.resize(diff[:,:,1],(8,4),interpolation=cv2.INTER_AREA)
        j,i=np.unravel_index(blocks.argmax(),blocks.shape)
        crop=lambda a:a[j*512:(j+1)*512,i*512:(i+1)*512]
        cv2.imencode('.png',np.hstack([crop(img),crop(mod)]))[1].tofile(qa/'MownControl.png')
    return dict(changed_pixels=total,peak_change=int(diff.max()),geometry_verified=True)
if __name__=='__main__':
    out.mkdir(exist_ok=True)
    summary={k:surface(k) for k in read_json(qa/'Meadow.json')['sources']}
    save_json(qa/'MownSurfaces.json',summary)
