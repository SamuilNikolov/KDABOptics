"""Audit the exact triangles, metre-scale surface mapping and baked imagery."""
from audit_tiles import inspect,out
from ground import Ground
from pavement import *
def validate():
    g=Ground()
    lookup=g.grid.reshape(-1,3).astype('<f4')
    ids=np.arange(513**2).reshape(513,513)[:-1,:-1].ravel()
    original=np.concatenate((ids[:,None]+[0,513,1],ids[:,None]+[1,513,514]))
    def canonical(points):
        data=np.ascontiguousarray(points,dtype='<f4')
        return np.sort(data.reshape(-1,9).view('V36').ravel())
    expect=canonical(lookup[original])
    chunks=[]
    meta={i['file']:i for i in read_json('Results/surfaces.json')}
    sectors={i['file']:i for i in read_json('Results/field_tiles.json')}
    stats=[]
    images=defaultdict(list)
    for node in read_json(out/'tileset.json')['root']['children']:
        name=node['content']['uri']
        if not name.startswith(('ground_','surface_')):continue
        p,faces,uv,image,n=inspect(out/name)
        chunks.append(p[faces])
        if name in sectors:
            s=sectors[name]
            assert list(image.shape[:2])==s['shape'] and len(faces)==s['faces']
            coordinate=np.array(s['center'])+(uv-.5)*image.shape[1::-1]*[s['pitch'],-s['pitch']]
            err=np.linalg.norm(coordinate-p[:,:2],axis=1)
            assert max(err)<.0003 and uv.min()>0 and uv.max()<1
            stats.append(dict(name=name,triangles=len(faces),max_uv_error_m=float(max(err))))
        if name=='surface_campus.glb':
            from campus import cam,GRID,PITCH as pitch
            reconstructed=(uv-.5)*[GRID*pitch,-GRID*pitch]+cam[:2]
            err=np.linalg.norm(reconstructed-p[:,:2],axis=1)
            assert max(err)<.0003 and uv.min()>0 and uv.max()<1
            stats.append(dict(name=name,triangles=len(faces),max_uv_error_m=float(max(err))))
            for file,sample in [('CampusWide',cv2.resize(image,(1280,1280),interpolation=cv2.INTER_AREA)),('CampusNear',image[1424:2592,1440:2800])]:
                cv2.imencode('.png',sample)[1].tofile(ROOT/f'Results/{file}.png')
        if name in meta:
            record=meta[name]
            origin=record['origin']
            rw=record['runway']
            a,f,r,L=runway_frame(rw)
            coordinate=origin+uv*np.array(image.shape[1::-1])*PITCH
            err=np.linalg.norm(a+coordinate@np.stack((f,r))-p[:,:2],axis=1)
            assert max(err)<.0003 and uv.min()>0 and uv.max()<1
            stats.append(dict(name=name,triangles=len(faces),max_uv_error_m=float(max(err))))
            margin=round((N-STEP/PITCH)/2)
            images[rw].append((name,image[:,margin:-margin].copy(),image[:,:2*margin].copy(),image[:,-2*margin:].copy()))
    actual=canonical(np.concatenate(chunks))
    assert np.array_equal(actual,expect)
    seams=[];strips=[]
    for rw in SPECS:
        ordered=sorted(images[rw])
        for (_,_,_,left),(name,_,right,_) in zip(ordered,ordered[1:]):
            # Compare common high-resolution texture guard bands, away from edge filtering.
            diff=cv2.absdiff(left[:,80:-80],right[:,80:-80])
            seams.append(dict(before=name,mean=float(diff.mean()),p99=float(np.percentile(diff,99))))
        broad=np.hstack([t[1] for t in ordered])
        height=broad.shape[0]
        strip=cv2.resize(broad,(1740,round(height*1740/broad.shape[1])),interpolation=cv2.INTER_AREA)
        strips.append(strip)
        lo,_,ymin,ymax,*_=SPECS[rw]
        rwstart=.3048*690 if rw=='07L' else 0.
        for x,d in [(rwstart,1),(runway_frame(rw)[-1],-1)]:
            y=round(height/2-(ymin+ymax)/2/PITCH)
            left=round((x-lo)/PITCH)
            sample=broad[y-216:y+216,left-48:left+848] if d>0 else broad[y-216:y+216,left-848:left+48]
            sample=np.rot90(sample,d)
            strips.append(cv2.resize(sample,(420,870),interpolation=cv2.INTER_AREA))
    board=np.full((sum(s.shape[0] for s in strips[::3])+950,1780,3),23,np.uint8)
    v=20
    for strip in strips[::3]:
        board[v:v+len(strip),20:1760]=strip
        v+=len(strip)+20
    for i,patch in enumerate([strips[1],strips[2],strips[4],strips[5]]):
        board[v:v+870,20+440*i:440+440*i]=patch
    Image.fromarray(board[:,:,::-1]).save(ROOT/'Results/Pavement.png')
    report=dict(unchanged_triangles=len(actual),surface_detail=stats,overlap_8bit=seams)
    save_json('Results/surface_check.json',report)
    print(report)
if __name__=='__main__':validate()
