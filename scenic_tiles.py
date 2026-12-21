"""Assemble a sibling tileset referencing unchanged baseline GLBs.
All creation happens in Results/Scenery/Build. Publication is local and explicit.
"""
from scenery_scan import original,out,read_json,save_json,inspect,np,cv2,model,profiles,roofs
from sitegeo import ROOT
from flight import Fleet,HZ
from airframe_pose import posed_hull
from scipy.spatial import cKDTree
import tiles,sys,hashlib,shutil,copy
stage=out/'Build'
assets=['oval','facilities','woodland','neighborhoods','eastern','surface_training']
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def district(glb):
    p,f,uv,tex,groups=model()
    keep=np.ones(len(p),bool)
    for key,index in profiles().items():
        a,b,top=roofs()[index]
        keep[a:b]=False
        print('Remove',key,a,b,len(top),flush=True)
    assert not np.any(np.ptp(keep[f].astype('i1'),axis=1))
    mask=keep[f[:,0]]
    tri=(np.cumsum(keep)-1)[f[mask]]
    assert np.allclose(p[keep][tri],p[f[mask]])
    return glb('neighborhoods.glb',p[keep],tri,uv[keep],tex)

def build(keys):
    import grandstand,terminal_detail,canopy_detail,training_apron,stands,canopy_review
    creators=dict(oval=grandstand.build,facilities=terminal_detail.build,woodland=canopy_detail.build,neighborhoods=district)
    stage.mkdir(exist_ok=True)
    previous=tiles.out
    try:
        tiles.out=stage
        for key in keys:
            if key in ('eastern','surface_training'):continue
            info=creators[key](tiles.glb)
            save_json(out/f'{key}.json',info)
        if set(keys).intersection(('facilities','neighborhoods','surface_training','eastern')):
            tiles.out=previous
            stands.run()
            tiles.out=stage
            training_apron.bake(tiles.glb)
    finally:tiles.out=previous

def route_buffers():
    result={}
    for name,track in Fleet().tracks.items():
        # Maximum sampled 3D radius. Allow one full tick and an extra metre.
        h=np.vstack([posed_hull(name,g,a) for g in (0.,.5,1.) for a in (0.,90.,180.,270.)])
        d=np.linalg.norm(track[:,:3]-np.roll(track[:,:3],1,0),axis=1)
        margin=float(np.linalg.norm(h,axis=1).max()+d.max()+1.)
        min_alt=float(h[:,2].min())
        pitch,roll=np.radians(track[:,4:6].T)
        lower=track[:,2]+min(0.,min_alt)-margin*(abs(np.sin(pitch))+abs(np.sin(roll)))-d.max()
        result[name]=(track,margin,lower)
    return result

def vegetation(p,circuits):
    count=read_json(out/'canopy.json')['remaining']
    corners=p[:4*count].reshape(-1,4,3)
    center=corners.mean(1)[:,:2]
    height=corners[:,2,2]
    radius=np.linalg.norm(corners[:,1]-corners[:,0],axis=1)*.5
    tree=cKDTree(center)
    out_data={}
    for key,(track,buffer,bottom) in circuits.items():
        use=bottom<height.max()+3
        pt=track[use,:2]
        pairs=tree.query_ball_point(pt,buffer+radius.max())
        rows=np.repeat(np.arange(len(pt)),[len(a) for a in pairs])
        trees=np.concatenate(pairs).astype(int)
        ok=np.linalg.norm(center[trees]-pt[rows],axis=1)<=buffer+radius[trees]
        values=bottom[use][rows[ok]]-height[trees[ok]]
        out_data[key]=dict(hits=len(values),minimum_vertical_m=float(values.min()) if len(values) else None,
            buffer_m=buffer)
    return out_data

def envelopes(p,f,circuits):
    # Rasterize a conservative upper bound per triangle into a half-metre grid.
    base=p.min(0)[:2]-52
    h,w=np.ceil((p.max(0)[:2]-base+52)*2).astype(int)[::-1]
    field=np.full((h,w),-500.,np.float32)
    tri=np.rint(2*(p[:,:2]-base)).astype('i')[f]
    heights=p[f,2].max(1)
    for j in heights.argsort():
        cv2.fillConvexPoly(field,tri[j],float(heights[j]))
    result={}
    for name,(track,buffer,bottom) in circuits.items():
        radius=int(np.ceil(2*buffer))+2
        x,y=np.rint(2*(track[:,:2]-base)).astype('i').T
        take=(x>=0)&(x<w)&(y>=0)&(y<h)
        mask=np.ones((2*radius+1,2*radius+1),np.uint8)
        peak=cv2.dilate(field,mask)[y[take],x[take]]
        values=(bottom[take]-peak)[peak>-400.]
        result[name]=dict(hits=len(values),minimum_vertical_m=float(values.min()) if len(values) else None,
                          buffer_m=buffer)
    return result

def manifest():
    src=original/'tileset.json'
    sheet=read_json(src)
    children=sheet['root']['children']
    retained=[node for node in children if node['content']['uri'] not in ('district.glb','groves.glb','surface_field_EN.glb')]
    assert len(retained)==len(children)-3
    envelope=np.asarray(sheet['root']['boundingVolume']['box'])
    limit=np.diag(envelope[3:].reshape(3,3))
    record={};checks={}
    paths=route_buffers()
    for key in assets:
        file=stage/(key+'.glb')
        entry=read_json(out/f'{key}.json')
        assert entry['content']['uri']==file.name
        entry['content']['uri']='Scenic/'+file.name
        v,f,uv,img,groups=inspect(file)
        box=np.array(entry['boundingVolume']['box'])
        reach=np.diag(box[3:].reshape(3,3))
        assert np.all(abs(box[:3]-envelope[:3])+reach<=limit)
        assert np.all(abs(v-box[:3])<=reach)
        assert len(v)==len(uv) and groups==1
        for j in range(0,len(f),25000):
            a,b,c=v[f[j:j+25000]].transpose(1,0,2)
            assert np.linalg.norm(np.cross(b-a,c-a),axis=1).min()>1e-9,key
        if key in ('oval','facilities'):checks[key]=envelopes(v,f,paths)
        if key=='woodland':checks[key]=vegetation(v,paths)
        retained.append(entry)
        record[key]=dict(vertices=len(v),triangles=len(f),sha256=sha(file))
        del v,f,uv,img
    def triangle_keys(file):
        v,f,*_=inspect(file)
        z=np.ascontiguousarray(v[f],dtype='<f4')
        z[z==0]=0
        return z.reshape(-1,9).view('V36').reshape(-1)
    actual=np.concatenate([triangle_keys(stage/(q+'.glb')) for q in ('eastern','surface_training')])
    assert np.array_equal(np.sort(actual),np.sort(triangle_keys(original/'surface_field_EN.glb')))
    sheet['root']['children']=retained
    assert len({e['content']['uri'] for e in retained})==len(retained)
    stats=dict(terrain_faces_unchanged=len(actual),parking=sha(out/'parking.json'),baseline=sha(src),assets=record,count=len(retained),trajectories=checks,hz=HZ)
    save_json(out/'Validation.json',stats)
    for key,res in checks.items():
        print(key,res)
        assert all(r['hits']==0 or r['minimum_vertical_m']>0 for r in res.values()),key
    save_json(stage/'Scenic.json',sheet)

def publish():
    stats=read_json(out/'Validation.json')
    sheet=read_json(stage/'Scenic.json')
    assert len(sheet['root']['children'])==stats['count'] and stats['baseline']==sha(original/'tileset.json')
    assert all(r['hits']==0 or r['minimum_vertical_m']>0 for checks in stats['trajectories'].values() for r in checks.values())
    dest=original/'Scenic'
    dest.mkdir(exist_ok=True)
    for name in assets:
        file=stage/(name+'.glb')
        assert sha(file)==stats['assets'][name]['sha256']
        temp=dest/(name+'.writing')
        shutil.copyfile(file,temp)
        assert sha(temp)==sha(file)
        temp.replace(dest/file.name)
    for node in sheet['root']['children']:assert (original/node['content']['uri']).is_file()
    assert stats['parking']==sha(out/'parking.json')
    shutil.copyfile(out/'parking.json',dest/'parking.json')
    target=original/'Scenic.json'
    save_json(target.with_suffix('.writing'),sheet)
    target.with_suffix('.writing').replace(target)

if __name__=='__main__':
    if sys.argv[1:]==['--publish']:publish()
    else:
        if '--validate' not in sys.argv:build(sys.argv[1:] or assets)
        manifest()
