"""Build a common obstruction reference from the installed static tile triangles.
Scores all lens settings against the same ENU rays. No inference inputs.
"""
import numpy as np
from sitegeo import ROOT,read_json,save_json
from fisheye_run import out,angles
from sightline import trace,bvh,exercise,inspect,tiles
from optics import axes
from collections import Counter
import hashlib

def sample():
    exercise()
    data=read_json(out/'190/00.json')['calibration']
    eye=np.asarray(data['cameras']['cam0']['enu'])
    for cam in data['cameras'].values():assert np.linalg.norm(eye-cam['enu'])<.0001
    # Quarter-degree azimuth grid. Finer sampling in the field elevation band.
    az=(np.arange(1440)+.5)/4
    el=np.concatenate([np.arange(-3.95,15,.1),np.arange(15.25,90,.5)])
    a,e=np.meshgrid(np.radians(az),np.radians(el))
    rays=np.stack([np.sin(a)*np.cos(e),np.cos(a)*np.cos(e),np.sin(e)],2).reshape(-1,3)
    dist=np.full(len(rays),2.e4)
    hits=np.zeros(len(rays),'i')
    sources=['open'];hashes={}
    for node in read_json(tiles/'tileset.json')['root']['children']:
        key=node['content']['uri']
        p,f,uv,tex,_=inspect(tiles/key)
        hashes[key]=hashlib.sha256((tiles/key).read_bytes()).hexdigest()
        alpha=np.ascontiguousarray(tex[:,:,3]) if tex.shape[2]==4 else np.empty((0,0),'B')
        tri,tree=bvh(p,f)
        trace(eye,rays,dist,hits,len(sources),p,tri,uv,alpha,tree)
        sources.append(key)
    hits=hits.reshape(e.shape)
    dist=dist.reshape(e.shape)
    assert hits.max()<len(sources) and dist.min()>.9 and len(sources)==42
    np.savez_compressed(out/'mask.npz',eye=eye,distance=dist,azimuth=az,elevation=el,hit=hits,sources=sources)
    save_json(out/'tiles.json',hashes)
    print(len(rays),dist.min(),Counter([sources[i] for i in hits.ravel()]).most_common(8))

def compute():
    saved=np.load(out/'mask.npz')
    az=saved['azimuth']
    el=saved['elevation']
    a,e=np.meshgrid(np.radians(az),np.radians(el))
    unit=np.stack([np.sin(a)*np.cos(e),np.cos(a)*np.cos(e),np.sin(e)],2)
    edges=np.r_[np.linspace(-4,15,191),np.linspace(15.5,90,150)]
    w=np.diff(np.sin(np.radians(edges)))[:,None]
    assert len(edges)==len(el)+1 and abs((edges[1:]+edges[:-1])*.5-el).max()<1.e-7
    heading=read_json('Data/rig.json')['heading_deg']
    results={};maps={}
    for fov,pitch in [(k,12) for k in angles]+[(135,25),(140,25),(135,12)]:
        key=f'{fov}_{pitch}'
        axes6=np.array([axes(heading+i*60,pitch)[0] for i in range(6)])
        n=((unit@axes6.T)>=np.cos(np.radians(fov/2))).sum(2)
        results[key]={};maps[key]=n.astype('uint8')
        for name,lo,hi in [('sky',0,90),('airport',-4,5),('low_sky',0,15)]:
            selected=w*((el>=lo)&(el<hi))[:,None]
            weights=selected/(selected.sum()*len(az))
            def measure(cond):return float((weights*cond).sum())
            rec={'pair':measure(n>=2),'minimum_views':int(n[(el>=lo)&(el<hi)].min())}
            for maxdist in (500,1000,5000):
                open_scene=saved['distance']>=maxdist
                rec[str(maxdist)]={'open':measure(open_scene),'one':measure((n>=1)&open_scene),'two':measure((n>=2)&open_scene),
                  'no_camera':measure((n==0)&open_scene),'one_only':measure((n==1)&open_scene)}
            results[key][name]=rec
        print(key,round(results[key]['sky']['1000']['two'],4),round(results[key]['airport']['1000']['two'],4))
    save_json(out/'occlusion.json',results)
    np.savez_compressed(out/'multiplicity.npz',**maps)
if __name__=='__main__':
    sample()
    compute()
