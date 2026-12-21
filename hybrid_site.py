"""Derive a local airport inset from the original surveyed meshes. No Google data processing."""
from sitegeo import ROOT,np,read_json,save_json,runways,llh,enu,geoid,roof_xy
import cv2,struct,json
from pathlib import Path
import tiles
base=tiles.out
out=base/'Hybrid'
folder=ROOT/'Results'/'Hybrid'
# Local survey ENU metres. Route along perimeter roads and open ground. An
# extension to the east encloses the local MicaPlex and its lidar canopy.
boundary=np.array([
 (-2275,-870),(-2070,-604),(-548,94),(-465,218),(-440,644),(-176,717),
 (-76,1008),(-260,1600),(110,1680),(350,1020),(707,940),(963,852),
 (1435,1050),(1570,1050),(1740,712),(1740,170),(1515,112),
 (1327,48),(1300,-717),(1140,-801),(488,-796),(391,-962),(183,-986),
 (103,-1223),(-313,-1255),(-298,-931),(-411,-828),
 (-505,-539),(-1990,-1198),(-2190,-1198)],dtype='f')
def signed(xy):
    return np.array([cv2.pointPolygonTest(boundary,tuple(map(float,p)),True) for p in xy])
def cut(path,terrain):
    data=path.read_bytes()
    n=struct.unpack_from('<I',data,12)[0]
    model=json.loads(data[20:20+n])
    binary=memoryview(data)[28+n:]
    acc=model['accessors']
    views=model['bufferViews']
    def attr(i,typ):
        a=acc[i];v=views[a['bufferView']]
        assert 'byteStride' not in v and not a.get('byteOffset')
        return np.frombuffer(binary,dtype=typ,count=v['byteLength']//4,offset=v['byteOffset']).reshape(a['count'],-1)
    # Preserve the original embedded texture, UVs, tangents and normals without
    # a JPEG recompression. Compact each primitive to its surviving vertices.
    blob=bytearray()
    def write(i,ar):
        a=acc[i]
        v=views[a['bufferView']]
        v.update(byteOffset=len(blob),byteLength=ar.nbytes)
        blob.extend(tiles.pad(ar.tobytes()))
        a.update(count=len(ar))
        if 'min' in a:a.update(min=ar.min(0).tolist(),max=ar.max(0).tolist())
    kept=[];points=[];total=0;after=0
    for prim in model['meshes'][0]['primitives']:
        attrs=prim['attributes']
        p=attr(attrs['POSITION'],'<f4')
        f=attr(prim['indices'],'<u4').reshape(-1,3)
        xy=p[:,[0,2]]*[1,-1]
        total+=len(f)
        if terrain:
            dist=signed(xy)
            # Overlap outside the mask only. Taper below the surrounding
            # ground to conceal small discrepancies in vertical datum.
            keep=dist[f].max(1)>=-28
        else:
            centers=xy[f].mean(1)
            keep=signed(centers)>4
        if not keep.any():continue
        sub=f[keep]
        indices,remap=np.unique(sub.ravel(),return_inverse=True)
        for key,number in attrs.items():
            ar=attr(number,'<f4')[indices].copy()
            if key=='POSITION':
                if terrain:ar[:,1]-=np.minimum(24,np.maximum(0,-dist[indices]-3)**2*.024)
                points.append(ar[:,[0,2,1]]*[1,-1,1])
            write(number,ar)
        after+=len(sub)
        write(prim['indices'],remap.astype('<u4').reshape(-1,1))
        kept.append(prim)
    if not kept:return None
    if len(kept)!=len(model['meshes'][0]['primitives']):
        # Empty primitives cannot be referenced by the rebuilt glTF.
        if len(kept)>0:
            used=sorted({i for q in kept for i in [*q['attributes'].values(),q['indices']]})
            kept_views=[acc[i]['bufferView'] for i in used]+[model['images'][0]['bufferView']]
            model['bufferViews']=[views[i] for i in kept_views]
            model['accessors']=[acc[i] for i in used]
            for a in model['accessors']:a['bufferView']=kept_views.index(a['bufferView'])
            for q in kept:
                q['attributes']={k:used.index(v) for k,v in q['attributes'].items()}
                q['indices']=used.index(q['indices'])
            model['images'][0]['bufferView']=len(kept_views)-1
    model['meshes'][0]['primitives']=kept
    image=model['bufferViews'][model['images'][0]['bufferView']]
    b=image['byteOffset']
    buf=binary[b:b+image['byteLength']]
    image['byteOffset']=len(blob)
    blob.extend(tiles.pad(bytes(buf)))
    model['buffers'][0]['byteLength']=len(blob)
    j=tiles.pad(json.dumps(model,separators=(',',':')).encode(),b' ')
    output=struct.pack('<4sIIII',b'glTF',2,28+len(j)+len(blob),len(j),0x4e4f534a)+j+struct.pack('<II',len(blob),0x004e4942)+blob
    (out/path.name).write_bytes(output)
    print(path.name,after,'/',total,flush=True)
    return dict(content=dict(uri='Hybrid/'+path.name),geometricError=0,boundingVolume=tiles.box(np.vstack(points)))
def make():
    out.mkdir(exist_ok=True);folder.mkdir(exist_ok=True,parents=True)
    scene=read_json(base/'Scenic.json')
    children=[]
    for node in scene['root']['children']:
        path=base/node['content']['uri']
        if path.name in ['horizon.glb','oval.glb','woodland.glb','canopy.glb']:continue
        surface=path.name.startswith(('ground_','surface_','eastern'))
        if surface or path.name=='neighborhoods.glb':
            leaf=cut(path,surface)
            if leaf:children.append(leaf)
        else:children.append(node)
    scene['root']['children']=children
    scene['root']['boundingVolume']=tiles.box(np.array([[-2400,-1400,-100],[1900,1800,160]]))
    save_json(base/'Hybrid.json',scene)
    config=dict(vertices=boundary.tolist())
    save_json(base/'Hybrid'/'mask.json',config)
    ll=llh(np.c_[boundary,np.zeros(len(boundary))])
    assert np.max(abs(enu(*ll.T)[:,:2]-boundary))<.00001
    anchors={'MicaPlex':enu(*roof_xy,22.38+geoid)}
    for name,(p,v,length) in runways.items():
        anchors[name]=p;anchors[name+' end']=p+v*length
    metrics={k:float(signed([v[:2]])[0]) for k,v in anchors.items()}
    print('Perimeter margins in metres',metrics)
    park=read_json(base/'Scenic/parking.json')['aircraft']
    margin=signed([r['enu'][:2] for r in park])
    print('Parking minimum',margin.min())
    from audit_tiles import inspect
    for node in children:
        key=node['content']['uri']
        if key.startswith('Hybrid/'):
            vertices,tri,uv,tex,_=inspect(base/key)
            assert tex.size>0 and np.isfinite(vertices).all() and tri.max()<len(vertices)
    save_json(folder/'Inset.json',dict(anchors_m={k:v.tolist() for k,v in anchors.items()},border_clearance_m=metrics,
        parked_clearance_m=float(margin.min()),vertices_llh=ll.tolist(),tiles=len(children)))
    u,v=np.meshgrid(np.arange(-2550,2050,3),np.arange(1800,-1500,-3))
    loc=llh(np.stack((u,v,u*0),axis=-1))
    photo=cv2.remap(tiles.rgb,((loc[:,:,0]-tiles.west)/(tiles.east-tiles.west)*4096).astype('f'),((loc[:,:,1]-tiles.north)/(tiles.south-tiles.north)*4096).astype('f'),cv2.INTER_LINEAR)
    def pix(p):return np.int32(np.round((np.array(p)[...,:2]*[1,-1]+[2550,1800])/3))
    cv2.polylines(photo,[pix(boundary)],True,(90,245,162),3,cv2.LINE_AA)
    for name,a in anchors.items():
        x,y=pix(a)
        cv2.circle(photo,(x,y),6,(36,215,255),-1)
        for width,color in [(4,(20,19,14)),(1,(255,255,255))]:cv2.putText(photo,name,(x+9,y-10),0,.7,color,width,cv2.LINE_AA)
    for row in park:cv2.circle(photo,tuple(pix(row['enu'])),2,(250,190,14),-1)
    cv2.imencode('.png',photo)[1].tofile(folder/'Inset.png')
    assert min(metrics.values())>40 and margin.min()>20
if __name__=='__main__':make()
