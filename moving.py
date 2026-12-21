"""Partition dimensioned exteriors without changing coordinates, materials or UVs.
All coordinates in OBJ centimetres, nose toward -X. Each hinge is approximate.
"""
from refine_airframes import Exterior,ROOT,paths,np,read_json,save_json
from collections import defaultdict
from pathlib import Path
import hashlib,json
from scipy.spatial import ConvexHull

parts={
 'C172P':{'RotorC':[41]},
 'DA42':{'RotorR':[18],'RotorL':[19],'Nose':[6,7,34],'MainR':[8,9,35],'MainL':[10,11,36]},
 'DA62':{'RotorR':[],'RotorL':[],'Nose':[10],'MainL':[12],'MainR':[13]},
 'A320neo':{'RotorL':[155],'RotorR':[164],'Nose':list(range(55,66)),'MainL':list(range(66,76)),'MainR':list(range(76,86))},
 'B739':{'RotorL':[43,44],'RotorR':[113,114],'Nose':list(range(94,105)),
      'MainL':[34,35,50,63,65,*range(71,76),80,81],'MainR':[107,108,117,*range(129,134),139,142,148,149]}}
# Established model-space hinges at the gear bays and shaft centres.
pivots={
 'C172P':{'RotorC':[-377,.5,143.8]},
 'DA42':{'Nose':[-238,0,90],'MainL':[-115,-155,91],'MainR':[-115,155,91],
         'RotorL':[-263,-177,127],'RotorR':[-263,177,127]},
 'DA62':{'Nose':[-318,0,99],'MainL':[-121,-165,102],'MainR':[-121,165,102],
         'RotorL':[-273,-173,136],'RotorR':[-273,173,136]},
 'A320neo':{'Nose':[-1361,0,216],'MainL':[-126,-386,304],'MainR':[-126,386,304],
           'RotorL':[-676,-585,234],'RotorR':[-676,585,234]},
 'B739':{'Nose':[-1675,7,174],'MainL':[12,-279,215],'MainR':[12,295,215],
         'RotorL':[-480,-507,180],'RotorR':[-480,498,180]}}
folder=ROOT/'SourceAssets/Articulated'
section_hulls={}

def split(key):
    if key=='A320neo':
        source=ROOT/'SourceAssets'/paths[key]
        indices=[item['index'] for item in read_json('Data/exterior_groups.json')[key] for _ in range(item['faces'])]
    else:
        source=ROOT/f'SourceAssets/Optical/Lab{key}/Lab{key}.obj'
        exterior=Exterior(key,index_only=True)
        indices=[k for ids in exterior.origin.values() for k in ids]
    directory=folder/key
    directory.mkdir(parents=True,exist_ok=True)
    V=[];UV=[];labels=[];faces=[]
    for row in source.read_text().splitlines():
        if row.startswith('v '):V.append(row)
        if row.startswith('vt '):UV.append(row)
        if row.startswith('usemtl '):material=row[7:].strip()
        if row.startswith('f '):
            labels.append(material)
            faces.append(tuple(tuple(int(i)-1 for i in v.split('/')[:2]) for v in row.split()[1:]))
    assert len(faces)==len(indices)
    if key!='A320neo':
        assert labels==[mat for mat,ids in exterior.origin.items() for k in ids]
    lookup={idx:role for role,ls in parts[key].items() for idx in ls}
    assert len(lookup)==sum(map(len,parts[key].values()))
    bins=defaultdict(lambda:defaultdict(list))
    duplicates=0
    positions=np.array([list(map(float,s.split()[1:4])) for s in V])
    if key=='C172P':
        original=[positions[[v for v,u in face]] for face,i in zip(faces,indices) if i==41]
        duplicate=[positions[[v for v,u in face]] for face,i in zip(faces,indices) if i==72]
        assert all(np.array_equal(a,b) for a,b in zip(original,duplicate,strict=True))
    for i,material,face in zip(indices,labels,faces,strict=True):
        if key=='C172P' and i==72:
            duplicates+=1
            continue
        part=i if isinstance(i,str) else lookup.get(i,'Body')
        if key=='B739':
            if i in (35,95,108):material='Tire'
            if i in (34,94,107):material='Hub'
        bins[part][material].append(face)
    assert set(bins)=={'Body',*pivots[key]}
    state={}
    section_hulls[key]={}
    allpoints=[];air=[]
    for part,mats in sorted(bins.items()):
        ids=sorted({v for rows in mats.values() for row in rows for v,t in row})
        tx=sorted({t for rows in mats.values() for row in rows for v,t in row})
        assert ids[0]>=0 and tx[0]>=0
        vmap={i:j for j,i in enumerate(ids,1)}
        uvmap={i:j for j,i in enumerate(tx,1)}
        name=key+'_'+part
        lines=['# FlightGear derivative. See SourceAssets/Fleet for notices.','mtllib '+name+'.mtl','o '+name]
        lines.extend(V[i] for i in ids)
        lines.extend(UV[i] for i in tx)
        mtl=[]
        for mat,rows in mats.items():
            lines.append('usemtl '+mat)
            mtl+=['newmtl '+mat,'Kd 0.5 0.5 0.5','d 1']
            lines.extend('f '+' '.join(f'{vmap[v]}/{uvmap[t]}' for v,t in f) for f in rows)
        data='\n'.join(lines)+'\n'
        (directory/(name+'.obj')).write_text(data)
        (directory/(name+'.mtl')).write_text('\n'.join(mtl)+'\n')
        p=positions[ids]
        section_hulls[key][part]=dict(pivot=pivots[key].get(part,[0,0,0]),
            points=p[ConvexHull(p,qhull_options='QJ').vertices].tolist())
        allpoints.extend(ids)
        if part=='Body' or part.startswith('Rotor'):air.extend(ids)
        state[part]=dict(asset=name,materials=list(mats),faces=sum(len(x) for x in mats.values()),
            pivot=pivots[key].get(part,[0,0,0]),lo=p.min(0).tolist(),hi=p.max(0).tolist(),
            sha256=hashlib.sha256(data.encode()).hexdigest())
    assert sum(v['faces'] for v in state.values())+duplicates==len(faces)
    allv=positions[allpoints]
    extended=allv.min(0)
    assert np.allclose(extended[2],0.,atol=.01)
    dims=np.ptp(allv,axis=0)
    expected=next(a['dimensions'] for a in read_json('Data/scene.json')['aircraft'] if a['id']==key)
    assert max(abs(dims-np.array(expected)*100))<.1
    air=positions[air]*[-.01,.01,.01]
    print(key,'extended',dims,'gear up bottom m',air[:,2].min(),'duplicate faces removed',duplicates)
    return dict(parts=state,source_faces=len(faces),duplicates=duplicates,
        stowed_hull=air[ConvexHull(air).vertices].tolist())
if __name__=='__main__':
    save_json('Data/articulation.json',{k:split(k) for k in paths})
    save_json('Data/section_hulls.json',section_hulls)
