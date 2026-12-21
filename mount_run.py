"""Measure the separated-aperture rig on the original held-out flight schedule."""
from profile_run import settings,collect,launch_capture,SimpleNamespace,frozen,validate
from response_capture import zero,mild
from sitegeo import ROOT,read_json,save_json
import hashlib,sys,shutil

out=ROOT/'Results/Mount'
# field, tilt, off-axis displacement, render method, capture size, optics, static actors
cases={
    'site':(135,25,0,'full',1536,zero,True),
    'bare':(135,25,0,'full',1536,zero,False),
    'base':(135,25,0,'full',1536,mild,True),
    'broad':(190,12,0,'full',1536,mild,True),
    'offset':(135,25,.12,'full',1536,mild,True),
    'offset190':(190,12,.12,'full',1536,mild,True),
    'planar':(135,25,.12,'planar',1536,mild,True),
    'larger':(135,25,.12,'planar',2048,mild,True),
    'cached':(135,25,.12,'cached',1536,mild,True),
    'cached_clear':(135,25,.12,'cached',1536,zero,True),
}
def design(name):
    f,p,r,path,n,response,parked=cases[name]
    s=settings('tilted' if f==135 else 'wide')
    assert s['pitch']==p and set(s['fields'])=={f}
    return dict(**s,radius=r,planar=path in ('planar','cached'),layered=path=='cached',cube=n,
                response=list(response),scenic=True,airline=True,parked=parked)
def hashes():
    files=['mount_run.py','parallax.py','response_capture.py','Sim/Content/KDABTiles/Scenic.json',
        'Sim/Content/KDABTiles/Scenic/parking.json','Results/Scenery/Validation.json',
        'Sim/Source/OpticsImaging/Private/ProjectLens.cpp',
        'Sim/Source/KDABOptics/OpticsFeed.cpp','Sim/Source/KDABOptics/Articulation.cpp',
        'Sim/Source/KDABOptics/ScenicSite.cpp','Sim/Source/KDABOptics/OpticsFeed.h']
    data=frozen()
    data.update({f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files})
    for key,item in read_json('Results/Scenery/Validation.json')['assets'].items():
        f=ROOT/'Sim/Content/KDABTiles/Scenic'/(key+'.glb')
        data[f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
        assert data[f.name]==item['sha256']
    return data

def run(name):
    folder=out/name
    config=design(name)
    if (folder/'run.json').exists():raise ValueError('capture exists')
    if shutil.disk_usage(ROOT).free<8e9:raise ValueError('disk reserve')
    folder.mkdir(parents=True,exist_ok=True)
    sha=hashes()
    if name!='site':assert sha==read_json(out/'site/plan.json')['sha256']
    save_json(folder/'plan.json',dict(**config,sha256=sha))
    args=SimpleNamespace(label='mount',edge=1024,step_hz=12,electrons=0,**config)
    separate=config['radius']>0 and not config['planar']
    seconds=470 if separate else 150 if config['cube']==2048 else 103 if config['planar'] else 92
    launch_capture(folder,args,sha,collect,seconds)
    log=(folder/'run.log').read_text(errors='replace')
    assert 'Optics enhanced scenery parked='+('42' if config['parked'] else '0') in log
    assert 'Optics B739 airline paint active' in log
if __name__=='__main__':run(sys.argv[1])
