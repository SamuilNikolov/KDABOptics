"""Attribute losses after image-only tracking. Do not use these categories to tune on test images."""
from fisheye_gallery import Plate,base,ink,teal,gold,pale
from fisheye_run import angles,out
from fisheye_score import Fleet,read_json,save_json,np,lens_from_record
from airframe_pose import posed_hull,animation
from optics import axes
from collections import Counter
import sys

def geometry(folder):
    fleet=Fleet()
    states=[]
    reference=read_json(out/'190/obstruction.json')
    for idx in range(30):
        item=read_json(folder/f'{idx:02d}.json')
        detail=read_json(folder/f'{idx:02d}.score.json')
        subject=item['plan']['subject']
        spec=fleet.info[subject]
        target=fleet.at(np.array([r['t'] for r in item['rows']]))[subject]
        lenses=[lens_from_record(item['calibration'],i) for i in range(6)]
        rows=[]
        for n in range(15,30):
            pose=animation(subject,spec,item['rows'][n]['t']+spec['offset'])
            cloud=posed_hull(subject,pose['gear'],pose['shaft_deg'])@axes(*target[n,3:])+target[n,:3]
            cameras={}
            for i,lens in enumerate(lenses):
                xy,ok=lens.project(cloud)
                if not ok.all():continue
                span=float(np.ptp(xy,axis=0).max())
                margin=float(lens.radius-np.linalg.norm(xy-lens.center,axis=1).max())
                cameras[i]=(span,margin)
            potential=len(cameras)
            match=detail['matching'][n-7]
            measurement=detail['nominal'][n-15]
            assert match['frame']==measurement['n']==n
            alive={(i,k) for i,k in match['pairs']}
            ids=[i for i,k in alive]
            assert set(ids)<=set(cameras) and len(ids)==len(set(ids))
            valid=measurement['state']=='measured'
            agreement=sum((q['camera'],q['track']) in alive for q in measurement['per_lens'])
            matched=len(alive)
            stage=('no_pair' if potential<2 else 'no_pair_match' if matched<2 else
                   'acquisition' if measurement['locked']<2 else 'lost' if not valid else
                   'unsupported' if agreement<2 else 'confirmed')
            count6=sum(q[0]>=6 for q in cameras.values())
            rows.append(dict(frame=n,stage=stage,whole=potential,at_least_6=count6,matches=matched,
                           locked=measurement['locked'],valid=valid,supported_views=agreement,
                           spans_and_margins=cameras,matching_cameras=sorted(ids)))
        ref=reference[idx]
        assert ref['subject']==subject and ref['phase']==item['plan']['phase']
        states.append(dict(plan=item['plan'],open_vertex_fraction_at_19=ref['open_fraction'],
                           rows=rows,counts=dict(Counter(z['stage'] for z in rows))))
    totals=Counter(z['stage'] for k in states for z in k['rows'])
    actual=read_json(folder/'summary.json')['totals']
    assert totals['confirmed']==actual['confirmed'] and sum(totals.values())==450
    result=dict(totals=dict(totals),items=states)
    save_json(folder/'support.json',result)
    print(folder.parent.name,folder.name,totals)
    return result

def overview(fields,tag=''):
    board=Plate(1568,402+len(fields)*77)
    board.head('Where the second observation is lost','450 scored moments per setting. Each moment appears once, at the first unmet requirement. The same 30 clips are used for every field.')
    kinds=['no_pair','no_pair_match','acquisition','lost','unsupported','confirmed']
    labels=['Clipped','Few matches','No lock','Lock lost','Unsupported','Supported']
    colors=['#ac8174','#495d76','#c69b5a','#dc795b','#af649a','#62d9ba']
    for i,(label,color) in enumerate(zip(labels,colors)):
        x=650+i*149
        board.d.rectangle((x,136,x+17,153),color)
        board.word(x+23,136,label,16,ink)
    board.word(31,137,'Field',18,ink,True)
    board.word(149,137,'Share of scored frames',18,ink,True)
    for j,field in enumerate(fields):
        folder=out/str(field)
        data=read_json(folder/'support.json') if (folder/'support.json').is_file() else geometry(folder)
        y=195+77*j
        board.word(35,y+6,str(field)+'°',24,ink,True)
        x=150
        for i,key in enumerate(kinds):
            count=data['totals'].get(key,0);w=count*1.025
            if count:board.d.rectangle((x,y,x+w,y+37),colors[i])
            x+=w
            board.word(673+i*149,y+9,count,20,teal if key=='confirmed' else ink,key=='confirmed')
    y=209+77*len(fields)
    for j,s in enumerate([
         'Clipped    Fewer than two complete hull projections. The projection test ignores obstructions.',
         'Few matches    Fewer than two one-to-one image matches near the projected hulls. This includes occlusion and weak signal.',
         'No lock or lock lost    Two matches existed but the trusted acquisition interval or continued tracking did not maintain both.',
         'Unsupported    A measured angle lacked two matching track IDs. Supported    At least two matched, locked views produced the angle.']):
        board.word(33,y+j*36,s,17)
    board.save(tag+'Losses')

if __name__=='__main__':
    if len(sys.argv)>1:
        for folder in sys.argv[1:]:geometry(out/folder)
    else:
        complete=[f for f in angles if (out/str(f)/'summary.json').exists()]
        overview(complete,'' if len(complete)==len(angles) else 'Interim')
