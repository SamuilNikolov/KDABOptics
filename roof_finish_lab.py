"""Alternative synthetic weathered metal on the same MicaPlex roof mesh.
Only local roof data, no downloaded material textures or changes to the survey fit.
"""
import json,struct
import numpy as np
import cv2
from hybrid_site import base,tiles,read_json,save_json
from detail import frame,cam
from audit_tiles import inspect
cv2.setNumThreads(1)
out=base/'RoofLab'
rng=np.random.default_rng(280619)
def layer(w,h,nx,ny):
    return cv2.resize(rng.standard_normal((ny,nx),dtype='f'),(w,h),interpolation=cv2.INTER_CUBIC)
def finish(w,h,corners,equipment,fall):
    # The U axis crosses the pitch, the V axis runs down the fitted metal panels.
    l,y0=corners[0,:2];r,y1=corners[2,:2]
    x=np.linspace(l,r,h,dtype='f')[:,None]
    y=np.linspace(y0,y1,w,dtype='f')[None,:]
    pitch=.65
    across=y-y0-.26-.023
    rib=abs((across+.325)%pitch-.325)
    ids=np.floor(across/pitch).astype('i')+1
    # Each panel carries its own gain and weathering. Oxidation and drainage
    # accumulate toward the lower side without embedding a time-of-day shadow.
    panel=rng.normal(0,4,(1,int(ids.max())+1)).astype('f')[:,ids[0]]
    flow=((x-l)/(r-l))
    if fall<0:flow=1-flow
    margin=np.minimum(np.minimum(x-l,r-x),np.minimum(y-y0,y1-y))
    wear=np.clip(layer(w,h,12,17)*.26+.42,0,1)
    runoff=(1.5+6*flow)*layer(w,h,318,5)
    runoff+=layer(w,h,920,8)*2.5
    broad=layer(w,h,10,9)*4.2+layer(w,h,84,78)*1.75
    grain=layer(w,h,w,h)*3.1
    residue=wear*(10+11*np.power(flow,3))
    aging=(9+16*wear)*np.exp(-margin/.31)+18*np.exp(-rib/.044)
    # The adjacent module curbs and service housings collect dirt at the foot.
    footing=np.zeros((h,w),'f')
    for X,Y,W,H in equipment:
        if X+W<l-3 or X>r+3 or Y+H<y0-3 or Y>y1+3:continue
        dx=np.maximum(np.maximum(X-x,x-X-W),0)
        dy=np.maximum(np.maximum(Y-y,y-Y-H),0)
        d=np.sqrt(dx*dx+dy*dy)
        footing=np.maximum(footing,40*np.exp(-d/.22)+17*np.exp(-d/.88))
    # Narrow corner runs and roller lines vary across each sheet.
    edge=5*np.exp(-abs(rib-.065)/.018)-3*np.exp(-abs(rib-.154)/.025)
    value=panel+runoff+broad+grain-residue-aging-footing+edge
    color=np.empty((h,w,3),np.uint8)
    for i,k in enumerate([184,183,178]):
        color[:,:,i]=np.clip(k+value+[-6,0,3][i]*wear,48,230)
    # Roughness and metalness are linear glTF channels G and B, respectively.
    rough=np.clip(.54+.14*wear+.004*aging+.004*footing-.0018*panel+.006*grain,.42,.9)
    return color,np.rint(255*rough).astype('uint8')
def material(path,mask):
    raw=path.read_bytes()
    n=struct.unpack_from('<I',raw,12)[0]
    g=json.loads(raw[20:20+n])
    length,kind=struct.unpack_from('<II',raw,20+n)
    block=raw[28+n:]
    assert len(block)==length and kind==0x004e4942
    # OpenCV writes BGR. Dielectric coated roofing, roughness and occlusion unused R.
    image=np.zeros((4096,4096,3),np.uint8)
    image[:,:,1]=mask
    image[:,:,2]=255
    data=cv2.imencode('.png',image,[cv2.IMWRITE_PNG_COMPRESSION,2])[1].tobytes()
    g['bufferViews'].append(dict(buffer=0,byteOffset=length,byteLength=len(data)))
    g['images'].append(dict(bufferView=len(g['bufferViews'])-1,mimeType='image/png'))
    g['textures'].append(dict(source=1,sampler=0))
    pbr=g['materials'][0]['pbrMetallicRoughness']
    pbr.update(baseColorFactor=[.49,.51,.54,1],roughnessFactor=1.,metallicFactor=0.,metallicRoughnessTexture=dict(index=1))
    block+=tiles.pad(data)
    g['buffers'][0]['byteLength']=len(block)
    j=tiles.pad(json.dumps(g,separators=(',',':')).encode(),b' ')
    path.write_bytes(struct.pack('<4sIIII',b'glTF',2,28+len(j)+len(block),len(j),0x4e4f534a)+j+struct.pack('<II',len(block),kind)+block)
def build():
    out.mkdir(exist_ok=True)
    p,t,uv,tex,_=inspect(base/'Hybrid/micaplex.glb')
    assert tex.shape==(4096,2048,3)
    xyz=(p-cam*[1,1,0])@frame.T
    coords=uv*np.array([2048,4096])
    starts=np.flatnonzero(np.linalg.norm(coords-[8,5],axis=1)<.1)
    assert len(starts)==3
    color=np.zeros((4096,4096,3),'uint8')
    color[:,:2048]=tex
    mask=np.full((4096,4096),224,'uint8')
    mask[2048:3072,:2048]=89
    equipment=[(38.2,13.3,10.5,7.7),(44,8.8,6.5,18.8),(47.3,9,3.2,4),(50.5,15.1,3,11.5),
        (48,-2,2.4,6),(50.6,27.2,2.2,6.1)]+[(x-.4,y-.41,.8,.82) for x,y in [(22.5,12.2),(22.5,13.4),(22.6,14.7),(29,1.5),(39,32.2),(-3,32.8)]]
    y=0
    for i,h,fall in zip(starts,[1760,1440,896],[1,-1,-1]):
        corners=xyz[i:i+4]
        assert np.allclose(coords[i:i+4],[[8,5],[2036,5],[2036,1525],[8,1525]])
        a,b=finish(2032,h-16,corners,equipment,fall)
        color[y:y+h,2048:]=cv2.copyMakeBorder(a,8,8,8,8,cv2.BORDER_REPLICATE)
        mask[y:y+h,2048:]=cv2.copyMakeBorder(b,8,8,8,8,cv2.BORDER_REPLICATE)
        coords[i:i+4]=[[2056,y+8],[4088,y+8],[4088,y+h-8],[2056,y+h-8]]
        y+=h
    assert y==4096
    old=tiles.out
    try:
        tiles.out=out
        name='roof.glb'
        node=tiles.glb(name,p,t,coords/4096,color)
        material(out/name,mask)
        q,f,u,img,_=inspect(out/name)
        assert np.array_equal(p,q) and np.array_equal(t,f) and np.array_equal(color,img)
        assert np.allclose(coords/4096,u)
        node['content']['uri']='RoofLab/'+name
        for src,dst in [('CopseLab','RoofLab'),('MeadowLab','RoofMeadowLab')]:
            scene=read_json(base/(src+'.json'))
            layers=scene['root']['children']
            k,=[i for i,a in enumerate(layers) if a['content']['uri']=='Hybrid/micaplex.glb']
            layers[k]=node
            save_json(base/(dst+'.json'),scene)
    finally:tiles.out=old
    report=dict(original_vertices=len(p),original_triangles=len(t),geometry_unchanged=True,roof_sections=len(starts),
        roughness_percentiles=(np.percentile(mask[:,2048:],[1,50,99])/255.).tolist(),bytes=(out/name).stat().st_size)
    save_json('Results/Overnight/RoofFinish.json',report)
    print(report)
if __name__=='__main__':build()
