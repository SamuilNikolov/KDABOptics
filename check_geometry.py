from optics import *
from scenario import mount
rig=read_json('Data/rig.json')
scene=read_json('Data/scene.json')
ue=read_json('Results/assembly.json')
assert ue.get('saved') and ue['registration_error_cm']<.1
rng=np.random.default_rng(42)
a=rng.normal(size=(12000,3));a/=np.linalg.norm(a,axis=1)[:,None]
points=enu(*mount)+a*rng.uniform(10,5000,(len(a),1))
assert np.max(np.abs(enu(*llh(points).T)-points))<1e-4
count=np.zeros(len(points),int)
report={}
for camera,readback in zip(rig['cameras'],ue['cameras'],strict=True):
    lens=Lens(rig,camera)
    assert np.max(abs(lens.R[0]*[1,-1,1]-readback['forward']))<1e-5
    uv,visible=lens.project(points)
    count+=visible
    rays,ok=lens.rays(uv[visible])
    err=np.linalg.norm(rays-a[visible],axis=1).max()
    assert err<1e-6 and ok.all()
    checks={}
    for ac in scene['aircraft']:
        xyz=enu(*ac['llh'])
        xy,vis=lens.project(xyz)
        if vis:checks[ac['id']]=dict(gear_anchor_px=xy.tolist(),range_m=np.linalg.norm(xyz-lens.eye))
    report[camera['id']]=dict(max_inverse_error=err,targets=checks)
sky=count[a[:,2]>=0]
assert sky.min()>=2
report['sky_min_overlap']=int(sky.min())
report['sky_mean_overlap']=float(sky.mean())
save_json('Results/geometry.json',report)
print('Round trip and camera alignment passed. Sky min overlap',sky.min())
