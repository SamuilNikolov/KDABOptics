"""Make an isolated wind fixture layer, retaining every fixed base and pole.
All geometry local to the standalone testbed. No traffic or weather feed changes."""
from hybrid_site import base,tiles,read_json,save_json,np
from audit_tiles import inspect
from pathlib import Path
from itertools import product
import sys
qa=Path('Results/Overnight')
out=base/'ConeLab'
def build():
    out.mkdir(exist_ok=True)
    wind=[item for item in read_json('Results/fixtures.json')['fixtures'] if item['kind']=='wind']
    assert len(wind)==4
    pos,f,uv,tex,_=inspect(base/'Hybrid/fixtures.glb')
    retain=np.ones(len(pos),bool)
    for obj in wind:
        a,b=obj['first'],obj['last']
        assert b-a==1872
        center=pos[a:a+24,:2].mean(0)
        assert np.max(abs(center-obj['xyz'][:2]))<.0002
        rel=pos[a:b]-obj['xyz']
        assert np.max(abs(rel[:24,:2]))<.8 and abs(rel[144:168,2].max()-5.93)<.001
        assert np.min(rel[168:,2])>3.4
        # Retain the concrete pad and six pole sections. Replace the
        # fixed arm and sleeve with a movable collar and two-sided fabric.
        retain[a+7*24:b]=False
    keepface=retain[f].all(1)
    assert (retain[f].any(1)==keepface).all()
    ids=np.flatnonzero(retain)
    t=np.searchsorted(ids,f[keepface])
    old=tiles.out
    try:
        tiles.out=out
        node=tiles.glb('fixtures.glb',pos[ids],t,uv[ids],tex)
    finally:tiles.out=old
    q,g,v,img,_=inspect(out/'fixtures.glb')
    assert np.array_equal(q,pos[ids]) and np.array_equal(g,t) and np.array_equal(v,uv[ids]) and np.array_equal(img,tex)
    node['content']['uri']='ConeLab/fixtures.glb'
    save_json(out/'bases.json',dict(positions=[k['xyz'] for k in wind]))
    count=0
    for prefix in product(('','Mown'),('','Woodline'),('','Bough'),('','Shed'),('','Cable')):
        for item in ['CopseLab','RoofLab','MeadowLab','RoofMeadowLab']:
            name=''.join(prefix)+item+'.json'
            table=read_json(base/name)
            entries=table['root']['children']
            j,=[i for i,l in enumerate(entries) if l['content']['uri']=='Hybrid/fixtures.glb']
            entries[j]=node
            save_json(base/('Cone'+name),table)
            count+=1
    result=dict(manifests=count,bases=len(wind),retained_faces=len(t),removed_faces=len(f)-len(t))
    save_json(qa/'ConeGeometry.json',result)
    print(result)
if __name__=='__main__':build()
