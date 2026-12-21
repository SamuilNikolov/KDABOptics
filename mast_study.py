"""Probe static scene geometry for possible occlusion at the virtual MicaPlex mast.

All labels here are post-hoc. The tracker never receives these rays.
"""
from sightline import tiles,inspect,bvh,trace,Fleet,posed_hull,animation,axes,Counter
from sitegeo import ROOT,read_json,save_json,np,llh,enu
from mount_run import out as mount
from fisheye_gallery import Plate,ink,pale,rail,gold,teal
import hashlib,sys

out=ROOT/'Results/Mast'
heights=(.5,1,1.5,2,3,4.5,6,9,12)
def inputs():
    fleet=Fleet()
    items=[]
    points=[]
    for j in range(30):
        w=read_json(mount/'base'/f'{j:02d}.json')
        centers=np.array([q['enu'] for q in w['calibration']['cameras'].values()])
        if not j:eye=centers[0]
        assert abs(centers-eye).max()<.00001
        name=w['plan']['subject']
        t=w['rows'][19]['t']
        p=fleet.at(t)[name]
        a=animation(name,fleet.info[name],t+fleet.info[name]['offset'])
        vertices=posed_hull(name,a['gear'],a['shaft_deg'])@axes(*p[3:])+p[:3]
        points.append(vertices)
        items.append(dict(id=name,j=j,phase=w['plan']['phase'],time_s=t,range_m=float(np.linalg.norm(p[:3]-eye))))
    return eye,items,points

def run():
    out.mkdir(exist_ok=True)
    center,items,pts=inputs()
    cuts=np.cumsum([0]+list(map(len,pts)))
    xyz=np.vstack(pts)
    elevation=read_json('Data/rig.json')['mast_m']
    lo,la,h=llh(center)
    test={}
    for ht in heights:
        origin=enu(lo,la,h+ht-elevation)
        if ht==elevation:assert np.linalg.norm(origin-center)<1.e-5
        d=xyz-origin
        lengths=np.linalg.norm(d,axis=1)
        test[ht]=[origin,d/lengths[:,None],lengths-.02,np.zeros(len(d),'i')]
    manifest=tiles/'Scenic.json'
    names=['open']
    for node in read_json(manifest)['root']['children']:
        file=node['content']['uri']
        if not file.endswith('.glb'):raise ValueError(file)
        p,f,uv,tex,_=inspect(tiles/file)
        mask=np.ascontiguousarray(tex[:,:,3]) if tex.shape[2]==4 else np.empty((0,0),'B')
        # All eyes sit next to each other, far inside the outer boundary.
        sub,tree=bvh(p,f)
        for tag,(origin,rays,lengths,flags) in test.items():
            trace(origin,rays,lengths,flags,len(names),p,sub,uv,mask,tree)
        names.append(file)
        print(file,len(f),flush=True)
        del p,f,uv,tex,tree,sub,mask
    assert len(names)==45
    rows=[]
    for j,it in enumerate(items):
        sl=slice(*cuts[j:j+2])
        data=[]
        for ht,(origin,rays,lengths,flags) in test.items():
            arr=flags[sl]
            blocked=arr!=0
            objects=Counter(names[v] for v in arr[blocked])
            data.append(dict(mast_m=ht,clear=float(np.mean(~blocked)),intercepted=int(blocked.sum()),
                   first=objects.most_common(3),median_range_m=float(np.median(lengths[sl][blocked])) if blocked.any() else None))
        rows.append(dict(**it,n=len(arr),measurements=data))
    save_json(out/'Visibility.json',dict(heights=heights,center=center.tolist(),llh=[lo,la,h],nominal=elevation,
            tiles=names[1:],manifest=hashlib.sha256(manifest.read_bytes()).hexdigest(),rows=rows))

def report():
    d=read_json(out/'Visibility.json')
    ref=d['heights'].index(1.5)
    fx=read_json(ROOT/'Results/TargetEffect/base/effect.json')
    selected=[i for i,q in enumerate(d['rows']) if any(x['clear']<.999 for x in q['measurements']) or q['phase'] in ('final','roll')]
    board=Plate(1600,557+len(selected)*59)
    board.head('Can the rooftop see the aircraft?','Elevation sweep at the estimated MicaPlex west roof. One fixed instant per clip. Percentages are unobstructed 3D hull samples, before optical losses.')
    board.word(34,146,'Virtual mast height above the roof',21,ink,True)
    board.word(34,194,'At 1.5 m, the last columns show the main blocking tile and the effect of removing the aircraft from actual Unreal images.',18)
    for x,label in [(34,'Aircraft'),(187,'Phase'),(1055,'At 1.5 m'),(1370,'Changed eyes')]:
        board.word(x,258,label,18,pale,True)
    for i,v in enumerate(heights):board.word(342+78*i,258,f'{v:g} m',17,teal if i==ref else pale,True)
    for j,idx in enumerate(selected):
        q=d['rows'][idx]
        y=310+j*59
        if j%2==0:board.d.rectangle((20,y-14,1577,y+39),'#162737')
        board.word(34,y,q['id'],19,ink,True)
        board.word(187,y,q['phase'].capitalize(),18,pale)
        check=fx['rows'][idx]
        assert check['verified'] and check['subject']==q['id'] and check['t']==q['time_s']
        for i,v in enumerate(q['measurements']):
            x=338+78*i
            frac=v['clear']
            if i==ref:board.d.rectangle((x-4,y-11,x+66,y+36),'#224255')
            label='100' if frac==1 else '0' if frac==0 else '<1' if frac<.005 else '>99' if frac>.995 else f'{100*frac:.0f}'
            board.word(x+31,y+10,label,17,teal if frac>=.5 else gold,True,'mm')
        blockers=q['measurements'][ref]['first']
        tile=blockers[0][0].split('/')[-1].split('.')[0] if blockers else 'Open'
        board.word(1055,y,tile,17)
        visible=sum(x['peak']>=3 for x in check['views'])
        board.word(1372,y,f"{visible} / {len(check['views'])}",19,ink,True)
        print(idx,q['id'],q['phase'],tile,visible,[round(a['clear'],2) for a in q['measurements']])
    for i,s in enumerate([
        'All 44 detailed site tiles are tested. The 42 parked and five moving actors are excluded from ray intersections. Rows include rolls, finals and obstructed clips.',
        'Changed eyes have ≥3 levels of RGB change in at least one channel near the projected aircraft, out of the views containing the full target.',
        'This geometric fraction depends on the distribution of mesh vertices. It does not measure visible area or detection probability.',
        'The roof datum and real obstructions are unsurveyed. Changing virtual height here does not change the saved MicaPlex rig.']):
        board.word(34,329+59*len(selected)+44*i,s,17,pale)
    board.im.save(out/'Visibility.png')
if __name__=='__main__':
    if '--report' not in sys.argv:run()
    report()
