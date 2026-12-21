"""Prepare an optional exterior with restored windows and nacelle-specific slots."""
from mesh_audit import parts,ROOT,np,read_json,save_json
from moving import parts as moving_parts
from collections import defaultdict,Counter
from scipy.spatial import ConvexHull
import hashlib

folder=ROOT/'SourceAssets/Airline'
def run():
    folder.mkdir(exist_ok=True,parents=True)
    v,faces,groups,uv=parts('B739')
    dynamic={i for ids in moving_parts['B739'].values() for i in ids}
    bins=defaultdict(list)
    frame=[]
    for i,label,start,count,lo,hi,mat in groups:
        if i in dynamic:continue
        slot={'Texture_6b2e988e9f':'Fuselage','Texture_89262cede3':'Fin',
              'Texture_8201c4f0f2':'Elevator','Paint':'Paint','Glass':'Glass'}[mat]
        if i in (51,54,57,58,118,121,124,125):slot='Nacelle'
        if i in (53,120):slot='Lip'
        if i in (52,59,119,126,17):slot='Exhaust'
        if i in (55,122):slot='Mount'
        if i==166:slot='LeadingEdge'
        for row in faces[start:start+count]:
            f=[tuple(map(int,k.split('/')[:2])) for k in row.split()[1:]]
            if i==31:frame.append([k for k,t in f])
            bins[slot].append(f)
    # The original cockpit frame has open panes. Follow the six inner loops.
    edges=Counter((x,y) for f in frame for x,y in zip(f,f[1:]+f[:1]))
    boundary={a:b for a,b in edges if (b,a) not in edges}
    assert len(boundary)==sum((b,a) not in edges for a,b in edges)
    rims=[]
    while boundary:
        a=next(iter(boundary));rim=[a]
        while True:
            a=boundary.pop(a)
            if a==rim[0]:break
            rim.append(a)
        rims.append(rim)
    panes=sorted(rims,key=lambda row:np.ptp(v[np.array(row)-1],axis=0).sum())[:6]
    assert len(rims)==7 and sorted(map(len,panes))==[4,4,12,12,12,12]
    base=read_json('Data/articulation.json')['B739']['parts']['Body']
    assert sum(len(rows) for rows in bins.values())==base['faces']+10
    original=np.unique([a for slot,rows in bins.items() if slot!='Glass' for f in rows for a,t in f])
    existing=v[original-1]
    new=np.unique([a for f in bins['Glass'] for a,t in f])
    planes=ConvexHull(existing,qhull_options='QJ').equations
    signed=float(np.max(v[new-1]@planes[:,:3].T+planes[:,3]))
    assert signed<.01,signed
    for rim in panes:
        p=v[np.array(rim)-1]
        v=np.vstack([v,p.mean(0)])
        for a,b in zip(rim,rim[1:]+rim[:1]):
            bins['Glass'].append([(b,1),(a,1),(len(v),1)])
    ids=sorted({a for rows in bins.values() for f in rows for a,t in f})
    tx=sorted({t for rows in bins.values() for f in rows for a,t in f})
    vi={i:j for j,i in enumerate(ids,1)}
    ti={i:j for j,i in enumerate(tx,1)}
    assert min(ids)>0 and max(ids)<=len(v) and min(tx)>0 and max(tx)<=len(uv)
    p=v[np.array(ids)-1]
    assert np.allclose(p.min(0),base['lo']) and np.allclose(p.max(0),base['hi'])
    name='B739Lab'
    obj=['# FlightGear derivative. See SourceAssets/Fleet for notices.','mtllib '+name+'.mtl','o '+name]
    obj.extend('v %.7f %.7f %.7f'%tuple(row) for row in p)
    obj.extend(uv[i-1] for i in tx)
    mtl=[]
    for key,rows in bins.items():
        obj.append('usemtl '+key)
        obj.extend('f '+' '.join(f'{vi[a]}/{ti[t]}' for a,t in f) for f in rows)
        mtl.extend(['newmtl '+key,'Kd 0.5 0.5 0.5','d 1'])
    path=folder/(name+'.obj')
    path.write_text('\n'.join(obj)+'\n')
    path.with_suffix('.mtl').write_text('\n'.join(mtl)+'\n')
    result=dict(asset=name,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),lo=base['lo'],hi=base['hi'],
           materials={k:len(x) for k,x in bins.items()},original_faces=base['faces'],restored_window_quads=10,
           largest_window_plane_distance_cm=signed,panes=panes)
    print(result)
    save_json(folder/'body.json',result)
if __name__=='__main__':run()
