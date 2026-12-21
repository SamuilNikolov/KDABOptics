"""Build local OGC 3D Tiles 1.1 from USGS imagery, DEM and building returns."""
from sitegeo import *
import cv2,struct
from PIL import Image
from registration import extent
out=ROOT/'Sim'/'Content'/'KDABTiles'
out.mkdir(exist_ok=True)
west,south,east,north=extent
rgb=cv2.imdecode(np.fromfile(ROOT/'Data/USGS/KDAB_USGS_Ortho_4096.png',np.uint8),cv2.IMREAD_COLOR)
dem=np.asarray(Image.open(ROOT/'Data/USGS/KDAB_3DEP_513.tif'))
def pad(b,fill=b'\0'):return b+fill*((-len(b))%4)
def glb(name,pts,faces,uv,tex,normals=None):
    data=bytearray()
    views=[];acc=[]
    def view(b):
        views.append(dict(buffer=0,byteOffset=len(data),byteLength=len(b)))
        data.extend(pad(b))
        return len(views)-1
    def attr(a,dtype,typ):
        a=np.ascontiguousarray(a,dtype=dtype)
        item=dict(bufferView=view(a.tobytes()),componentType=5126 if dtype=='<f4' else 5125,count=len(a),type=typ)
        if typ=='VEC3':item.update(min=a.min(0).tolist(),max=a.max(0).tolist())
        acc.append(item)
        return len(acc)-1
    # glTF +Y up -> 3D Tiles +Z up. Columns east, up, -north.
    # Each local cluster has an independent bounding box for UE frustum and shadow culling.
    # One texture and material per tile. No geometry simplification or vertex requantization.
    divisions=1
    if '--partition' in sys.argv:
        divisions={'canopy.glb':4,'groves.glb':6,'district.glb':4,'horizon.glb':4}.get(name,1)
    faces=np.asarray(faces)
    primitives=[]
    def make(p,texcoords,tri,n):
        pos=attr(p[:,[0,2,1]]*[1,1,-1],'<f4','VEC3')
        tid=attr(texcoords,'<f4','VEC2')
        idx=attr(tri.ravel(),'<u4','SCALAR')
        attrs=dict(POSITION=pos,TEXCOORD_0=tid)
        if n is not None:
            assert n.shape==p.shape and np.allclose(np.linalg.norm(n,axis=1),1,atol=1e-6)
            attrs['NORMAL']=attr(n[:,[0,2,1]]*[1,1,-1],'<f4','VEC3')
        primitives.append(dict(attributes=attrs,indices=idx,material=0))
    if divisions==1:make(pts,uv,faces,normals)
    else:
        center=pts[faces,:2].mean(1)
        grid=((center-center.min(0))*divisions/(np.ptp(center,axis=0)+.001)).astype(int)
        group=grid[:,1]*divisions+grid[:,0]
        for key in np.unique(group):
            tri=faces[group==key]
            used,local=np.unique(tri.ravel(),return_inverse=True)
            assert np.array_equal(tri.ravel(),used[local])
            make(pts[used],np.asarray(uv)[used],local,None if normals is None else normals[used])
    pavement=name.startswith('surface_')
    img=view((cv2.imencode('.jpg',tex,[cv2.IMWRITE_JPEG_QUALITY,93]) if pavement else cv2.imencode('.png',tex))[1].tobytes())
    obj=dict(asset={'version':'2.0','copyright':'USGS National Map & 3DEP, Volusia County'},scene=0,
        scenes=[dict(nodes=[0])],nodes=[dict(mesh=0)],buffers=[dict(byteLength=len(data))],bufferViews=views,accessors=acc,
        meshes=[dict(primitives=primitives)],
        materials=[dict(doubleSided=True,pbrMetallicRoughness=dict(baseColorTexture=dict(index=0),metallicFactor=0,roughnessFactor=.88))],
        textures=[dict(source=0,sampler=0)],samplers=[dict(wrapS=33071,wrapT=33071)],images=[dict(bufferView=img,mimeType='image/jpeg' if pavement else 'image/png')])
    # Cesium 2.18 exposes one alternate slot for BLEND. In this level it
    # resolves to M_Foliage, a depth-writing masked shader, never translucent.
    if tex.shape[2]==4:
        obj['materials'][0]['alphaMode']='BLEND'
    j=pad(json.dumps(obj,separators=(',',':')).encode(),b' ')
    raw=struct.pack('<4sIIII',b'glTF',2,28+len(j)+len(data),len(j),0x4e4f534a)+j+struct.pack('<II',len(data),0x004e4942)+data
    temp=out/(name+'.writing')
    temp.write_bytes(raw)
    temp.replace(out/name)
    return dict(boundingVolume=box(pts),geometricError=0,content=dict(uri=name))
def box(pts):
    a,b=pts.min(0)-1,pts.max(0)+1
    return {'box':np.r_[(a+b)/2,np.diag((b-a)/2).ravel()].tolist()}
def terrain(detailed=True):
    u,v=np.meshgrid(np.linspace(0,1,513),np.linspace(0,1,513))
    # The service adjusted to square pixels. DEM samples are pixel centres.
    height=cv2.remap(dem.astype('f'),(u*513-.5).astype('f'),(v*513-.5).astype('f'),
                     cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    grid=enu(west+u*(east-west),north+v*(south-north),height+geoid)
    uv=np.stack((u,v),axis=-1)
    n=128
    a=np.arange((n+1)**2).reshape(n+1,n+1)[:-1,:-1].ravel()
    faces=np.vstack([np.column_stack((a,a+n+1,a+1)),np.column_stack((a+1,a+n+1,a+n+2))])
    if detailed:
        from pavement import Surfaces
        from campus import Campus
        from field_surface import Field
        field=Field(rgb)
        strips=Surfaces(rgb,field)
        site=Campus()
    for j in range(4):
        for i in range(4):
            region=np.s_[j*n:j*n+n+1,i*n:i*n+n+1]
            vertices=grid[region].reshape(-1,3)
            remaining=strips.allocate(vertices,faces) if detailed else faces
            if detailed:remaining=site.allocate(vertices,remaining)
            if detailed:remaining=field.allocate(vertices,remaining)
            if not len(remaining):
                # Keep the original DEM grid accessible to ground.py even for
                # a fully detailed region. All 16 sectors retain outer facets.
                raise ValueError('missing base terrain sector')
            yield glb(f'ground_{j}_{i}.glb',vertices,remaining,uv[region].reshape(-1,2)*4-[i,j],rgb[j*1024:(j+1)*1024,i*1024:(i+1)*1024])
    if detailed:
        yield site.bake(glb,rgb,field)
        yield from field.bake(glb,rgb)
        yield from strips.bake(glb)
def buildings():
    from sheds import build
    return build(glb)
if __name__=='__main__':
    transform=np.eye(4);transform[:3,:3]=basis.T;transform[:3,3]=xyz
    from detail import micaplex,vegetation
    if '--architecture-only' in sys.argv:
        from forecourt import make
        doc=read_json(out/'tileset.json')
        revised={n['content']['uri']:n for n in (buildings(),micaplex(glb),make(glb))}
        old=doc['root']['children']
        assert set(revised)=={'park.glb','micaplex.glb','forecourt.glb'}<=set(n['content']['uri'] for n in old)
        doc['root']['children']=[revised.get(n['content']['uri'],n) for n in old]
        save_json(out/'tileset.json',doc)
        sys.exit(0)
    if '--field-only' in sys.argv:
        from field_surface import Field
        from audit_tiles import inspect
        field=Field(rgb)
        doc=read_json(out/'tileset.json')
        nodes=doc['root']['children']
        for node in nodes:
            key=node['content']['uri']
            if not key.startswith('surface_field_'):continue
            pts,faces,*_=inspect(out/key)
            assert not len(field.allocate(pts,faces))
        doc['root']['children']=[n for n in nodes if not n['content']['uri'].startswith('surface_field_')]+list(field.bake(glb,rgb))
        save_json(out/'tileset.json',doc)
        sys.exit(0)
    if '--landmarks-only' in sys.argv:
        from landmarks import build
        doc=read_json(out/'tileset.json')
        doc['root']['children']=[n for n in doc['root']['children'] if n['content']['uri']!='landmarks.glb']+[build(glb)]
        save_json(out/'tileset.json',doc)
        sys.exit(0)
    if '--canopy-only' in sys.argv:
        old=read_json(out/'tileset.json')
        leaves={node['content']['uri']:node for node in vegetation(glb)}
        children=old['root']['children']
        assert set(leaves)=={'branches.glb','canopy.glb'}<=set(q['content']['uri'] for q in children)
        old['root']['children']=[leaves.get(q['content']['uri'],q) for q in children]
        save_json(out/'tileset.json',old)
        sys.exit(0)
    if '--fixtures-only' in sys.argv:
        children=read_json(out/'tileset.json')['root']['children']
    elif '--park-only' in sys.argv:
        children=[q for q in read_json(out/'tileset.json')['root']['children'] if q['content']['uri'] not in ('canopy.glb','branches.glb','park.glb','micaplex.glb')]
        children.extend([buildings(),micaplex(glb),*vegetation(glb)])
    elif '--terrain-only' in sys.argv:
        children=list(terrain('--basic' not in sys.argv))
        children.extend(q for q in read_json(out/'tileset.json')['root']['children'] if not q['content']['uri'].startswith(('ground_','surface_')))
    elif '--region-only' in sys.argv:
        children=[q for q in read_json(out/'tileset.json')['root']['children'] if q['content']['uri'] not in ('district.glb','groves.glb','horizon.glb')]
        assert len(children)>=19
    else:
        children=list(terrain('--basic' not in sys.argv))+[buildings(),micaplex(glb),*vegetation(glb)]
    if not any(s in sys.argv for s in ('--terrain-only','--park-only','--fixtures-only')):
        from district import district
        from horizon import context
        children.extend(district(glb,rgb))
        children.append(context(glb))
        from landmarks import build
        children=[q for q in children if q['content']['uri']!='landmarks.glb']
        children.append(build(glb))
    if '--park-only' in sys.argv or not any(s in sys.argv for s in ('--region-only','--terrain-only','--fixtures-only')):
        from forecourt import make
        children=[q for q in children if q['content']['uri']!='forecourt.glb']
        children.append(make(glb))
    if '--park-only' not in sys.argv and '--region-only' not in sys.argv:
        children=[q for q in children if q['content']['uri']!='fixtures.glb']
        if '--fixtures-only' in sys.argv or ('--basic' not in sys.argv and (ROOT/'Data/circuits.json').is_file()):
            from field_fixtures import build
            children.append(build(glb,rgb))
        else:
            print('Fixtures deferred. After flight.py run python tiles.py --fixtures-only')
    node=dict(transform=transform.T.ravel().tolist(),boundingVolume=box(np.array([[-15200,-15200,-120],[15200,15200,120]])),geometricError=500,refine='ADD',children=children)
    save_json(out/'tileset.json',dict(asset={'version':'1.1'},geometricError=500,root=node))
