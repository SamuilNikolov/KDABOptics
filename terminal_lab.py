"""Finer canopy at high angular resolution. Derive shoots only from local
LiDAR-linked BoughLab geometry. Preserve the location and vertical extent
of every crown. Never process any streamed data or replace an original tile.
"""
from bough_lab import base,inspect,tiles,read_json,save_json,np,cv2,folder,review,unit
import struct,json,sys
from pathlib import Path
cv2.setNumThreads(1)
out=base/'TerminalLab'
rng=np.random.default_rng(92172)
def normals(path):
    raw=path.read_bytes()
    n=struct.unpack_from('<I',raw,12)[0]
    doc=json.loads(raw[20:20+n])
    assert len(doc['meshes'][0]['primitives'])==1
    attr=doc['meshes'][0]['primitives'][0]['attributes']
    acc=doc['accessors'][attr['NORMAL']]
    buf=doc['bufferViews'][acc['bufferView']]
    assert acc['componentType']==5126 and buf['byteLength']==acc['count']*12
    return np.frombuffer(raw,'<f4',acc['count']*3,28+n+buf['byteOffset']).reshape(-1,3)[:,[0,2,1]]*[1,-1,1]

def foliage(img):
    # Thin the opaque rim at the existing masked-material threshold and
    # deepen the tonal spacing between shaded growth and the outer twigs.
    size=img.shape[0]//4
    v,u=np.indices((size,size),dtype='f')/size-.5
    radius=np.hypot(v,u)
    tex=img.copy()
    for i in range(16):
        t=tex[i//4*size:(i//4+1)*size,i%4*size:(i%4+1)*size]
        loose=cv2.resize(rng.normal(size=(12,12)).astype('f'),(size,size),interpolation=cv2.INTER_CUBIC)
        fleck=cv2.resize(rng.normal(size=(40,40)).astype('f'),(size,size),interpolation=cv2.INTER_CUBIC)
        rim=np.clip((radius+.031*loose+.021*fleck-.31)*7.2,0,1)
        alpha=t[:,:,3]
        t[:,:,3]=np.clip(np.where(alpha<200,alpha*.65,alpha)*(1.-.80*rim),0,255)
        brightness=.97+.037*(i%4-1)+np.clip(.094*loose+.093*fleck,-.32,.32)
        t[:,:,:3]=np.clip(t[:,:,:3]*brightness[:,:,None]*[1.012,.989,.958]+[2,1,1],0,255)
    return tex

def shoots(pos,faces,uv,normals,trees):
    # The original curved spray has nine vertices centred about a limb tip.
    # Keep the inner dome and distribute three outward branchlets around it.
    # Smaller terminal foliage carries its own normal, texture and silhouette.
    q=pos.reshape(-1,9,3)
    normal=normals.reshape(-1,9,3)
    centers=q[:,[0,2,6,8]].mean(1)
    tangent=(q[:,2]-q[:,0])*.5
    upward=(q[:,6]-q[:,0])*.5
    z=unit(np.cross(tangent,upward))
    size=np.minimum(np.linalg.norm(tangent,axis=1),np.linalg.norm(upward,axis=1))
    assert np.min(size)>.001
    n=len(q)
    center_normal=unit(normal.mean(1))
    inner=centers[:,None]+.765*(q-centers[:,None])
    points=[inner.reshape(-1,3)]
    norms=[unit(.77*normal+.23*center_normal[:,None]).reshape(-1,3)]
    faces_out=[faces]
    coords=[uv]
    slot=np.floor(4*uv.reshape(n,9,2)[:,4]).astype(int)
    count=len(pos)
    phase=rng.uniform(0,6.283,(n,1))
    ti=unit(tangent)
    yi=unit(upward)
    for j in range(3):
        angle=phase+j*2.094+rng.uniform(-.29,.29,(n,1))
        x=np.cos(angle)
        y=np.sin(angle)
        branch=x*ti+y*yi
        end=centers+(x*tangent+y*upward)*rng.uniform(.45,.79,(n,1))+z*size[:,None]*rng.uniform(-.25,.3,(n,1))
        axis=unit(-y*ti+x*yi+rng.normal(0,.34,(n,1))*z)
        shoot=unit(branch+z*rng.uniform(-.83,.85,(n,1)))
        side=axis*size[:,None]*rng.uniform(.26,.48,(n,1))
        length=shoot*size[:,None]*rng.uniform(.35,.56,(n,1))
        corners=np.stack([end-side-length,end+side-length,end+side+length,end-side+length],1)
        outward=unit(.71*center_normal+.39*branch+[0,0,.18])
        norm=unit(outward[:,None]+.22*(corners-end[:,None])/size[:,None,None])
        ids=np.broadcast_to(np.array([[0,1,2],[0,2,3]]),(n,2,3)).copy()
        flip=(np.cross(side,length)*outward).sum(1)<0
        ids[flip]=ids[flip,:,::-1]
        tri=ids+count+4*np.arange(n)[:,None,None]
        k=slot.copy()
        k[:,0]=np.clip(k[:,0]+rng.integers(-1,2,n),0,3)
        tex=(k[:,None]+[[.005,.995],[.995,.995],[.995,.005],[.005,.005]])*.25
        points.append(corners.reshape(-1,3))
        norms.append(norm.reshape(-1,3))
        faces_out.append(tri.reshape(-1,3))
        coords.append(tex.reshape(-1,2))
        count+=n*4
    # Restore the observed tree top and bottom uniformly across each tree.
    z0=pos.reshape(trees,-1,3)[:,:,2]
    h=[p.reshape(trees,-1,3)[:,:,2] for p in points]
    lo=np.min([i.min(1) for i in h],axis=0)[:,None]
    hi=np.max([i.max(1) for i in h],axis=0)[:,None]
    for block in h:
        block[:]=z0.min(1)[:,None]+(block-lo)/(hi-lo)*np.ptp(z0,axis=1)[:,None]
    assert np.max(abs(np.max([i.max(1) for i in h],0)-z0.max(1)))<1e-5
    assert np.max(abs(np.min([i.min(1) for i in h],0)-z0.min(1)))<1e-5
    return tuple(np.concatenate(lst) for lst in (points,faces_out,coords,norms))

def build():
    out.mkdir(exist_ok=True)
    old=tiles.out
    report={}
    replaces={}
    layers=read_json(review/'BoughLab.json')['layers']
    try:
        tiles.out=out
        for key in ('perimeter_0','copse_near','copse_middle','copse_far'):
            name=key+'.glb'
            src=folder/name
            pos,faces,uv,img,_=inspect(src)
            trees=layers[key]['trees']
            p,f,st,nor=shoots(pos,faces,uv,normals(src),trees)
            tex=foliage(img)
            node=tiles.glb(name,p,f,st,tex,nor)
            check,g,ts,leaf,_=inspect(out/name)
            assert np.max(abs(p-check))<.0003 and np.array_equal(g,f)
            assert np.max(abs(st-ts))<1e-6 and np.array_equal(tex,leaf)
            assert np.all((ts>=0)&(ts<=1))
            node['content']['uri']='TerminalLab/'+name
            replaces['BoughLab/'+name]=node
            def area(a):
                return round(float((cv2.resize(a[:,:,3],(128,128),interpolation=cv2.INTER_AREA)>104).mean()),4)
            report[key]=dict(trees=trees,original_triangles=len(faces),triangles=len(f),old_area=area(img),new_area=area(tex))
            print(key,report[key],flush=True)
            del p,f,st,nor,check,g,ts
    finally:tiles.out=old
    count=0
    for manifest in sorted(base.glob('*Bough*Lab.json')):
        if manifest.name.startswith('Terminal'):continue
        original=read_json(manifest)
        entries=original['root']['children']
        if sum(x['content']['uri'] in replaces for x in entries)!=4:continue
        entries[:]=[replaces.get(x['content']['uri'],x) for x in entries]
        assert all((base/x['content']['uri']).is_file() for x in entries)
        save_json(base/('Terminal'+manifest.name),original)
        count+=1
    print('manifests',count)
    assert count>0
    save_json(review/'TerminalLab.json',dict(layers=report,manifests=count))
if __name__=='__main__':build()
