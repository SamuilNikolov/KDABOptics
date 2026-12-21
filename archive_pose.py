"""Reproduce old static-mesh circuit tracks for archived capture verification only."""
from flight import Gear,circuit,Ground,Fleet,np,ROOT,save_json
from contact import load_mesh,ConvexHull
from sequence import frames
def build():
    ground=Ground()
    fleet=Fleet()
    versions={}
    support={}
    archive=ROOT/'Data/Archive'
    archive.mkdir(exist_ok=True)
    for key in fleet.tracks:
        gear=Gear(key,ground)
        v=load_mesh(key)
        gear.hull=h=v[ConvexHull(v).vertices]
        a=np.radians(gear.pitch)
        z=h[:,2]*np.cos(a)+h[:,0]*np.sin(a)
        gear.contacts=h[z<z.min()+.003]
        versions[key]=circuit(key,ground,gear)[0]
        support[key]=h.tolist()
    fleet.tracks=versions
    errors={}
    for study in [None]+[q.stem for q in (ROOT/'Data/Studies').glob('*.json')]:
        error=0;count=0
        for meta,path in frames(study):
            if 'moving_sections' in meta['aircraft']['C172P']:continue
            expected=fleet.at(meta['time_s'])
            for key,item in meta['aircraft'].items():
                d=np.linalg.norm(item['enu']-expected[key][:3])
                error=max(float(d),error)
                count+=1
        if not count:continue
        assert error<.0001,(study,error)
        errors[study or 'sequence']=dict(count=count,max_m=error)
    print(errors)
    save_json('Results/legacy_pose.json',errors)
    np.savez_compressed(archive/'ground_v1.npz',**versions)
    save_json('Data/Archive/hulls_v1.json',support)
if __name__=='__main__':build()
