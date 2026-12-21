"""Validate local mesh chunks, material coverage and georeferenced bounds."""
from tiles import ROOT,out,read_json,save_json,glb,np,cv2,struct

def inspect(file):
    data=file.read_bytes()
    ident,v,size,n,chunk=struct.unpack_from('<4sIIII',data)
    assert ident==b'glTF' and v==2 and size==len(data)
    import json
    model=json.loads(data[20:20+n])
    def read(i):
        view=model['bufferViews'][i]
        start=28+n+view['byteOffset']
        return memoryview(data)[start:start+view['byteLength']]
    def attr(i):
        a=model['accessors'][i]
        ar=np.frombuffer(read(a['bufferView']),dtype={5126:'<f4',5125:'<u4'}[a['componentType']])
        return ar.reshape(a['count'],-1)
    verts=[];uv=[];faces=[];count=0
    for primitive in model['meshes'][0]['primitives']:
        a=primitive['attributes']
        p=attr(a['POSITION'])
        if 'NORMAL' in a:
            normals=attr(a['NORMAL'])
            assert normals.shape==p.shape and np.allclose(np.linalg.norm(normals,axis=1),1.,atol=1.e-6)
        u=attr(a['TEXCOORD_0'])
        f=attr(primitive['indices']).reshape(-1,3)
        assert np.isfinite(p).all() and np.isfinite(u).all() and len(u)==len(p)
        assert f.max()<len(p)
        verts.append(p[:,[0,2,1]]*[1,-1,1])
        uv.append(u);faces.append(f+count)
        count+=len(p)
    img=np.frombuffer(read(model['images'][0]['bufferView']),np.uint8)
    return np.vstack(verts),np.vstack(faces),np.vstack(uv),cv2.imdecode(img,cv2.IMREAD_UNCHANGED),len(faces)

def audit(repack=False):
    summary={}
    for node in read_json(out/'tileset.json')['root']['children']:
        name=node['content']['uri']
        p,f,u,tex,num=inspect(out/name)
        if repack and name in ['groves.glb','district.glb','horizon.glb'] and num==1:
            glb(name,p,f,u,tex)
            old=np.column_stack((p,u))
            p,new_f,u,new_tex,num=inspect(out/name)
            assert np.array_equal(tex,new_tex)
            assert len(f)==len(new_f)
            # Match every triangle including winding, position, and UVs after spatial sorting.
            def sorted_triangles(v,t):
                records=np.ascontiguousarray(v[t],dtype='<f4')
                records[records==0]=0
                return np.sort(records.reshape(len(t),15).view('V60').ravel())
            assert np.array_equal(sorted_triangles(old,f),sorted_triangles(np.column_stack((p,u)),new_f))
            f=new_f
        box=np.asarray(node['boundingVolume']['box'])
        assert np.all(np.abs(p-box[:3])<=box[[3,7,11]]+.001)
        summary[name]=dict(primitives=num,triangles=len(f),vertices=len(p),size=(out/name).stat().st_size)
    totals={k:sum(r[k] for r in summary.values()) for k in ('primitives','triangles','vertices','size')}
    print(totals)
    save_json('Results/tile_check.json',dict(totals=totals,items=summary))
if __name__=='__main__':
    import sys
    audit('--partition' in sys.argv)
