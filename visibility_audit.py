"""Per-frame terrain sightline audit, separately from detection and comparison."""
from sightline import ROOT,np,read_json,save_json,tiles,inspect,Fleet,axes,posed_hull,animation,Counter,trace,bvh,exercise
from fisheye_run import out as initial
from profile_run import out as transfer
from tilted_run import folder_for
from optics import lens_from_record
from study_images import image,lens_image
from score_motion import project_hull
import zlib,sys,hashlib

sources={'original':initial/'190','transfer':transfer/'equidistant'}
def blocks():
    for node in read_json(tiles/'tileset.json')['root']['children']:
        name=node['content']['uri']
        p,f,uv,tex,_=inspect(tiles/name)
        mask=np.ascontiguousarray(tex[:,:,3]) if tex.shape[2]==4 else np.empty((0,0),'B')
        tri,tree=bvh(p,f)
        yield name,(p,tri,uv,mask,tree)

def scene():
    exercise()
    fleet=Fleet()
    records=[];rays=[];eye=None
    for label,folder in sources.items():
        for j in range(30):
            clip=read_json(folder/f'{j:02d}.json')
            key=clip['plan']['subject']
            specs=fleet.info[key]
            if eye is None:eye=np.array(clip['calibration']['cameras']['cam0']['enu'])
            assert all(np.linalg.norm(eye-q['enu'])<1.e-5 for q in clip['calibration']['cameras'].values())
            frames=clip['rows'][15:]
            path=fleet.at([row['t'] for row in frames])[key]
            for i,(row,state) in enumerate(zip(frames,path,strict=True)):
                pose=animation(key,specs,row['t']+specs['offset'])
                vertices=posed_hull(key,pose['gear'],pose['shaft_deg'])
                rays.append(vertices@axes(*state[3:])+state[:3]-eye)
                records.append(dict(set=label,clip=j,n=15+i,id=key,t=row['t']))
    endpoints=np.cumsum([0]+[len(a) for a in rays])
    vec=np.vstack(rays)
    del rays
    distance=np.linalg.norm(vec,axis=1)
    vec/=distance[:,None]
    distance-=.02
    hits=np.zeros(len(distance),'i')
    names=['open']
    for name,args in blocks():
        trace(eye,vec,distance,hits,len(names),*args)
        names.append(name)
    for i,row in enumerate(records):
        sl=slice(endpoints[i],endpoints[i+1])
        count=np.bincount(hits[sl])
        row['vertices']=int(count.sum())
        row['open']=int(count[0])
        row['blocked']={names[j]:int(v) for j,v in enumerate(count) if v and j}
        assert sum(row['blocked'].values())+row['open']==row['vertices']
    bench=read_json(initial/'190/obstruction.json')
    for row in records:
        if row['set']=='original' and row['n']==19:
            match=bench[row['clip']]
            assert match['subject']==row['id'] and abs(match['open_fraction']-row['open']/row['vertices'])<1.e-8
    assert len(records)==900
    result=dict(eye=eye.tolist(),rays=len(vec),tile_manifest=hashlib.sha256((ROOT/'Results/tile_check.json').read_bytes()).hexdigest(),
                circuit=hashlib.sha256((ROOT/'Data/circuits.json').read_bytes()).hexdigest(),tiles=names[1:],records=records)
    save_json(transfer/'terrain_audit.json',result)
    print(len(vec),'rays',len(names)-1,'tiles')
    for label in sources:
        print(label,Counter('clear' if not r['blocked'] else 'partial' if r['open'] else 'hidden' for r in records if r['set']==label))

def compare(folder,label,src=None):
    reference=read_json(transfer/'terrain_audit.json')
    rows=[r for r in reference['records'] if r['set']==label]
    totals=Counter();groups={}
    verify=read_json(folder/'summary.json')['totals']
    for j in range(30):
        q=read_json(folder/f'{j:02d}.json')
        for c in q['calibration']['cameras'].values():assert np.linalg.norm(np.array(c['enu'])-reference['eye'])<1.e-5
        score=read_json(folder/f'{j:02d}.score.json')
        for n in range(15,30):
            row=rows[15*j+n-15]
            assert row['clip']==j and row['n']==n and row['id']==q['plan']['subject'] and row['t']==q['rows'][n]['t']
            group=('clear' if not row['blocked'] else 'hidden' if not row['open'] else
                   'mostly_blocked' if row['open']<row['vertices']*.25 else 'partial')
            matches=set(map(tuple,score['matching'][n-7]['pairs']))
            ref=score['nominal'][n-15]
            count=sum((v['camera'],v['track']) in matches for v in ref['per_lens'])
            counts=Counter(total=1,measured=int(ref['state']=='measured'),confirmed=int(ref['state']=='measured' and count>=2),
                          nominal=int(ref['active']),shifted=int(score['shifted'][n-15]['active']))
            totals.update(counts)
            groups.setdefault(group,Counter()).update(counts)
    assert totals['confirmed']==verify['confirmed'] and totals['measured']==verify['available']
    result=dict(categories={k:dict(v) for k,v in groups.items()},total=dict(totals))
    save_json(folder/'occlusion_stats.json',result)
    print(folder.parent.name,folder.name,{k:(q['confirmed'],q['total']) for k,q in groups.items()})
if __name__=='__main__':
    if 'trace' in sys.argv:scene()
    if 'first' in sys.argv:
        for name in ['repeat','low','balanced','reserve','phase']:
            compare(folder_for(name)/'motion','original')
    if 'transfer' in sys.argv:
        from profile_run import designs
        for name in designs:
            if (transfer/name/'metrics.json').exists():compare(transfer/name,'transfer')
