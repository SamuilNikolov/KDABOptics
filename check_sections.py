"""Audit the installed UE moving assets and independent section projections."""
import hashlib
import numpy as np
from sitegeo import ROOT,read_json,save_json
from airframe_pose import animation,posed_hull,sections,transform,envelope
from flight import Fleet,sample,Ground
from optics import axes

def verify():
    plan=read_json('Data/articulation.json')
    import_report=read_json('Results/part_import.json')
    assert import_report['success'] and len(import_report['parts'])==26
    old=read_json('Data/gear.json')
    fleet=Fleet()
    terrain=Ground()
    audit={}
    for key,spec in fleet.info.items():
        model=plan[key]
        refs=sections()[key]
        assert set(refs)==set(model['parts'])
        assert sum(q['faces'] for q in model['parts'].values())+model['duplicates']==model['source_faces']
        bounds=[]
        for role,q in model['parts'].items():
            name=q['asset']
            obj=ROOT/'SourceAssets/Articulated'/key/(name+'.obj')
            report=import_report['parts'][name]
            assert report['source']==q['sha256']==hashlib.sha256(obj.read_text().encode()).hexdigest()
            assert (ROOT/'Sim/Content/Moving'/(name+'.uasset')).stat().st_size>1024
            assert set(q['materials'])==set(report['slots']) and len(q['materials'])==len(report['assigned'])
            bounds.append(report['bounds_error_cm'])
            assert q['pivot']==refs[role]['pivot']
            if key=='B739' and role in ('MainL','MainR','Nose'):
                assert {'Hub','Tire'}<=set(report['assigned']),report
        assert max(bounds)<.04
        hull=np.array(old[key]['hull'])
        assert envelope(key,{'moving_sections':0},hull) is hull
        after=posed_hull(key,1.,0.)
        directions=np.random.default_rng(441).normal(size=(3,321))
        directions/=np.linalg.norm(directions,axis=0)
        delta=np.max(abs((after@directions).max(0)-(hull@directions).max(0)))
        assert delta<.0001,delta
        stowed=posed_hull(key,0.,0.)
        assert stowed[:,2].min()>(-.001 if key=='C172P' else .4)
        # Sweep the full disc, including the blade angle that comes closest to the surface.
        prop=np.vstack([transform(k,v['points'],v['pivot'],1,x)
                        for k,v in refs.items() if k.startswith('Rotor') for x in range(360)])
        floor=prop[:,2].min()
        assert floor>.2
        ev=spec['events']
        samples=np.r_[np.arange(0,ev['liftoff']+10,.1),np.arange(ev['touchdown']-2,ev['exit'],.15),
                      np.arange(ev['exit'],spec['period'],.6)]
        poses=sample(fleet.tracks[key],samples)
        gaps=[];contact=[]
        for t,pose in zip(samples,poses):
            motion=animation(key,spec,t)
            if t<ev['liftoff'] or t>ev['touchdown']:
                assert motion['gear']==1
                contact.append(len(gaps))
            vertices=posed_hull(key,motion['gear'],motion['shaft_deg'])
            pts=vertices@axes(*pose[3:])+pose[:3]
            gaps.append(float((pts[:,2]-terrain.z(pts[:,:2])).min()))
        assert min(gaps)>-.0005 and np.array(gaps)[contact].max()<.006,(
            key,min(gaps),samples[np.argmin(gaps)],np.array(gaps)[contact].max(),
            samples[contact][np.argmax(np.array(gaps)[contact])])
        for t in np.linspace(0,spec['period'],501):
            a=animation(key,spec,t)
            assert 0<=a['gear']<=1 and a==animation(key,spec,t)
            b=animation(key,spec,t+1.e-6)
            # Phase in degrees per second is six times RPM, including across the wrap.
            assert abs((b['shaft_deg']-a['shaft_deg'])%360/6.e-6-a['rpm'])<.002
        audit[key]=dict(max_bounds_error_cm=max(bounds),support_error_m=delta,stowed_min_z_m=stowed[:,2].min(),
                     shaft_sweep_min_z_m=floor,samples=len(gaps),min_gap_mm=min(gaps)*1000,
                     max_ground_gap_mm=np.array(gaps)[contact].max()*1000)
        print(key,audit[key],flush=True)
    save_json('Results/section_checks.json',audit)
if __name__=='__main__':verify()
