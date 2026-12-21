"""Optional six-channel layout. Four wide views plus two fixed views of the runway sector.
Does not modify the saved level, rig, detector or playback plan.
"""
from sitegeo import np,read_json
import bridge
aims=[(240.,.5,46.),(315.,12.,190.),(45.,12.,190.),(135.,12.,190.),(225.,12.,190.),(245.,2.,46.)]
approach=[(241.,.75,30.),*aims[1:5],(246.,1.25,30.)]
def configure(layout=aims):
    heading=read_json('Data/rig.json')['heading_deg']
    for i,(az,el,fov) in enumerate(layout):
        name=f'cam{i}'
        bridge.hub.push('camera',name,dict(t=0,forward=0,right=0,up=0,heading=(az-heading+180)%360-180,pitch=el,roll=0))
        bridge.hub.push('lens',name,dict(t=0,ev=14,fov=fov))
def ready(meta,direct,layout=aims):
    for i,(az,el,fov) in enumerate(layout):
        c=meta['cameras'][f'cam{i}']
        if c['direct']!=(direct and fov<=80) or c['fov']!=fov or c['ev']!=14:return False
        a,e=np.deg2rad([az,el])
        expected=[np.sin(a)*np.cos(e),np.cos(a)*np.cos(e),np.sin(e)]
        if np.linalg.norm(np.subtract(c['forward'],expected))>1e-5:return False
    return True
