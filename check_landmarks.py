"""Validate the actual delivered airside meshes. Designed for local simulation only."""
from sitegeo import ROOT,np,read_json,save_json
from audit_tiles import inspect,out
from flight import Fleet
from airside import zone_index
from landmark_scan import folder
from ground import Ground
import hashlib
def run():
    meta=read_json(folder/'geometry.json')
    tree=read_json('Results/groves.json')
    assert tree['crowns']+sum(tree['airfield_exclusions'].values())==88078
    p,f,uv,img,n=inspect(out/'groves.glb')
    if n==1:
        x=p.reshape(2,-1,4,3).mean(2)
        assert len(x[0])==tree['crowns'] and np.max(abs(x[0]-x[1]))<.001
        assert not np.any(zone_index(x[0]))
    p,f,uv,img,n=inspect(out/'landmarks.glb')
    assert len(f)==meta['triangles'] and len(p)==meta['groups'][-1]['end']
    a,b,c=p[f].transpose(1,0,2)
    assert min(np.linalg.norm(np.cross(b-a,c-a),axis=1))>1e-7
    fleet=Fleet()
    ground=Ground()
    dims={a['id']:a['dimensions'] for a in read_json('Data/scene.json')['aircraft']}
    report={}
    # Bound each group by its full axis-aligned box and each airframe by a
    # rotation-independent sphere about the bottom-centred mesh anchor.
    for record in meta['groups']:
        group=record['name']
        pts=p[record['first']:record['end']]
        lo,hi=pts.min(0),pts.max(0)
        bound={}
        for key,track in fleet.tracks.items():
            dist=np.linalg.norm(np.maximum(0,np.maximum(lo-track[:,:3],track[:,:3]-hi)),axis=1)
            radius=np.linalg.norm(np.array(dims[key])*[.5,.5,1])
            margin=float(dist.min()-radius)
            assert margin>2.,(group,key,margin)
            bound[key]=margin
        report[group]=dict(minimum_clearance_bound_m=bound,envelope=[lo.tolist(),hi.tolist()])
        if record['fit'] and 'kind' in record['fit']:
            delta=pts[:,2]-ground.z(pts[:,:2])
            assert abs(delta.min())<.0002 and (abs(delta)<.0002).sum()>=8,(group,delta.min())
            assert record['fit']['adjustment_m']<.05
            report[group]['tire_contact_m']=float(delta.min())
        if group=='tower':
            assert abs(hi[2]-record['fit']['top'])<.001
            assert lo[2]<record['fit']['bottom']
        if group=='pier':assert len(record['fit']['lamps'])==8
    current=out/'landmarks.glb'
    result=dict(groups=report,sha256=hashlib.sha256(current.read_bytes()).hexdigest(),
                least_margin_m=min(v for r in report.values() for v in r['minimum_clearance_bound_m'].values()))
    print('Mesh and replay bounds',result['least_margin_m'])
    save_json(folder/'check.json',result)
if __name__=='__main__':run()
