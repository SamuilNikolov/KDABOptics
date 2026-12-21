"""Assign physically distinct car paint, windscreens, lamps, metal and rubber.
Retain every vertex, the original swatches, indices, parking locations and bounds.
"""
from hybrid_site import base,tiles,read_json,save_json
from audit_tiles import inspect
import struct,json,cv2,numpy as np

def finish():
    original=base/'Hybrid/forecourt.glb'
    data=original.read_bytes()
    p,t,u,palette,_=inspect(original)
    assert palette.shape==(256,512,3)
    coords=u*np.array([8,4])
    assert np.allclose(coords%1,.5)
    ids=(coords[:,0].astype(int)+8*coords[:,1].astype(int))
    assert np.all(np.ptp(ids[t],axis=1)==0)
    # BGR to match OpenCV. glTF blue = metallic, green = perceptual roughness.
    orm=np.zeros_like(palette);orm[:,:,2]=255
    rough=[.33,.35,.31,.34,.36,.32,.31,.37,.84,.41,.37,.23,.24,.21,.38,.39,
           .87,.72,.52,.56,.68,.37,.31,.92,.93,.95,.85,.91,.29,.26,.49,.34]
    metal={9:.52,10:.83,18:.68,19:.30,30:.55}
    for i,r in enumerate(rough):
        y,x=divmod(i,8)
        orm[y*64:(y+1)*64,x*64:(x+1)*64,:2]=np.round([255*metal.get(i,0.),255*r])
    index=struct.unpack_from('<I',data,12)[0]
    model=json.loads(data[20:20+index])
    size,kind=struct.unpack_from('<II',data,20+index)
    block=data[28+index:]
    assert len(block)==size and kind==0x004e4942 and len(model['images'])==1
    png=cv2.imencode('.png',orm)[1].tobytes()
    model['bufferViews'].append(dict(buffer=0,byteOffset=size,byteLength=len(png)))
    model['images'].append(dict(bufferView=len(model['bufferViews'])-1,mimeType='image/png'))
    model['textures'].append(dict(source=1,sampler=0))
    model['materials'][0]['pbrMetallicRoughness'].update(roughnessFactor=1.,metallicFactor=1.,metallicRoughnessTexture=dict(index=1))
    block+=tiles.pad(png)
    model['buffers'][0]['byteLength']=len(block)
    js=tiles.pad(json.dumps(model,separators=(',',':')).encode(),b' ')
    folder=base/'FinishLot'
    folder.mkdir(exist_ok=True)
    file=folder/'forecourt.glb'
    file.write_bytes(struct.pack('<4sIIII',b'glTF',2,28+len(js)+len(block),len(js),0x4e4f534a)+js+struct.pack('<II',len(block),kind)+block)
    for left,right in zip((p,t,u,palette),inspect(file)[:4]):assert np.array_equal(left,right)
    assert np.array_equal(orm,cv2.imdecode(np.frombuffer(file.read_bytes()[28+len(js)+size:][:len(png)],np.uint8),cv2.IMREAD_COLOR))
    for name in ('RoofLab','CopseLab'):
        scene=read_json(base/(name+'.json'))
        node,=[k for k in scene['root']['children'] if k['content']['uri']=='Hybrid/forecourt.glb']
        node['content']['uri']='FinishLot/forecourt.glb'
        save_json(base/('Lot'+name+'.json'),scene)
    summary=dict(vertices=len(p),triangles=len(t),palette_slots=len(np.unique(ids)),mesh_unchanged=True,
                 original_palette=True,roughness=rough,metallic=metal)
    save_json('Results/Overnight/LotFinish.json',summary)
    print(len(t),'triangles with matched UVs')
if __name__=='__main__':finish()
