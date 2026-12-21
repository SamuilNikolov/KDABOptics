"""Test local building occlusion at recorded serials in A4 / M4.

Cast to a point inside the body envelope, nose, tail, tips, top and low point.
This tests a sparse set of geometric sightlines. No silhouettes, recognition,
streamed geometry, parked or moving objects, trees or terrain are evaluated.
"""
from pathlib import Path
from sightline import bvh,trace,exercise,inspect
from passage_check import ROOT,read,export,Fleet,np,hull,directions,lens_from_record
from hybrid_site import base
from collections import Counter

def buildings():
    names=['ParkLab/park.glb','RoofLab/roof.glb','Hybrid/landmarks.glb',
           'Hybrid/facilities.glb','ShedLab/hangars.glb','Hybrid/eastern.glb']
    source=read(base/'TerminalParkConeMownWoodlineBoughShedRoofLab.json')
    keys=[n['content']['uri'] for n in source['root']['children']]
    for key in names:
        assert keys.count(key)==1
        p,f,uv,img,_=inspect(base/key)
        triangles,tree=bvh(p,f)
        alpha=np.ascontiguousarray(img[:,:,3]) if img.shape[2]==4 else np.empty((0,0),'B')
        yield key,(p,triangles,uv,alpha,tree)

def measure(fleet,shapes,path,idx):
    t=read(path/'trial.json')
    actor=t['actor']
    cam=lens_from_record(dict(edge=t['edge'],cameras=t['lenses']),idx,True)
    points=hull(actor)
    order=[np.argmax(points[:,0]),np.argmin(points[:,0]),np.argmin(points[:,1]),
           np.argmax(points[:,1]),np.argmax(points[:,2]),np.argmin(points[:,2])]
    stations=np.concatenate([points.mean(axis=0,keepdims=True),points[order]])
    log=np.genfromtxt(path/'timestamps.csv',delimiter=',',names=True)
    times=log['scene_s']
    rays=directions(fleet,actor,times,cam,stations).reshape(-1,3)
    distances=np.linalg.norm(rays,axis=1)
    rays=np.ascontiguousarray(rays/distances[:,None])
    assert np.all(distances>30)
    tags=np.zeros(len(rays),'i')
    for tag,(name,shape) in enumerate(shapes,1):
        trace(np.ascontiguousarray(cam.eye),rays,distances,tags,tag,*shape)
    hits=tags.reshape(len(times),len(stations))
    blocked=np.any(hits!=0,axis=1)
    counts=Counter(shapes[i-1][0] for i in tags if i)
    return dict(run=path.parent.name,actor=actor,eye=idx,case=path.name,frames=len(times),
        rays=len(rays),blocked_center=int(np.count_nonzero(hits[:,0])),
        blocked_tip=int(np.count_nonzero(hits[:,3:5])),blocked_any=int(blocked.sum()),
        blocked_all=int(np.all(hits>0,axis=1).sum()),
        first_blocked_serial=int(log['serial'][blocked][0]) if blocked.any() else '',
        last_blocked_serial=int(log['serial'][blocked][-1]) if blocked.any() else '',
        buildings=' / '.join(f'{n} ({c})' for n,c in counts.most_common()))

def run():
    exercise()
    shapes=list(buildings())
    fleet=Fleet()
    rows=[]
    for folder in sorted([*ROOT.glob('[AM]4_*'),*ROOT.glob('M[67]_*'),*ROOT.glob('C5_vis*')]):
        if read(folder/'state.json',{}).get('stage')!='complete':continue
        req=read(folder/'request.json')
        if req['program'] not in ('departure','landing'):continue
        assert {'--park','--sheds','--roof','--terminal'}<=set(req['arguments'])
        for p in sorted(folder.glob('*/trial.json')):
            for idx in range(req['active']):
                m=measure(fleet,shapes,p.parent,idx)
                rows.append(m)
                if m['blocked_any']:print(*m.values())
    assert rows
    export('arc_buildings.csv',rows)
    print(len(rows),'views')
    for k in ('frames','rays','blocked_center','blocked_any','blocked_all'):
        print(k,sum(x[k] for x in rows))
if __name__=='__main__':run()
