"""Reconstruct the range study after inference. No detection or report feeds back to Unreal."""
import numpy as np,collections,zlib,hashlib,sys
from scipy.optimize import linear_sum_assignment
from sitegeo import ROOT,save_json,read_json,llh
from flight import Fleet
from optics import lens_from_record
from score_motion import project_hull
from monitor import Monitor,PersistentGate
from airframe_pose import posed_hull,animation
from PIL import Image,ImageDraw,ImageFont
from study_images import image,lens_image
out=ROOT/'Results/Coverage'
def score_clip(item,fleet):
    lenses=[lens_from_record(item['calibration'],i) for i in range(6)]
    eye=lenses[0].eye
    key=item['plan']['subject']
    rows=item['rows']
    assert len(rows)==30 and not any(q['objects'] for q in rows[:7])
    ts=np.array([r['t'] for r in rows])
    assert np.all((np.diff(ts)>0)&(np.diff(ts)<.35))
    truth=fleet.at(ts)
    # Compare identical, already frozen images twice. Only one simulated report
    # changes, strictly after the eight clean acquisition frames and a clean lead.
    measures=[]
    for direction in [0,40]:
        monitor=Monitor(fleet.info)
        gate=PersistentGate()
        reports={}
        for name,track in truth.items():
            path=track[:,:3].copy()
            if name==key:path[18:,0]+=direction
            reports[name]=llh(path)
        records=[]
        for n,row in enumerate(rows):
            if n<7:continue
            messages={k:dict(t=row['t'],lon=p[n,0],lat=p[n,1],h=p[n,2]) for k,p in reports.items()}
            tracks=monitor.step(row['t'],lenses,row['objects'],messages)
            if tracks is None:continue
            target=tracks[key]
            records.append(dict(n=n,active=gate.update(target),**target))
        assert [x['n'] for x in records]==list(range(15,30))
        measures.append(records)
    assert measures[0][:3]==measures[1][:3]
    assert all([(x['track'],x['camera']) for x in p['per_lens']]==[(x['track'],x['camera']) for x in q['per_lens']]
               for p,q in zip(*measures))
    summary=collections.Counter()
    details=[]
    preview=None
    for n,row in enumerate(rows):
        if n<7:continue
        shapes={}
        for name,points in truth.items():
            spec=fleet.info[name]
            pose=animation(name,spec,ts[n]+spec['offset'])
            shapes[name]=posed_hull(name,pose['gear'],pose['shaft_deg'])
        votes=0
        matches=set()
        for i,lens in enumerate(lenses):
            targets={}
            for name,points in truth.items():
                state=dict(enu=points[n,:3],heading_pitch_roll=points[n,3:])
                target=project_hull(lens,state,shapes[name])
                if target:targets[name]=target
            # One-to-one geometric matches for post-hoc counting. The denominator
            # retains projections hidden by terrain, structures or foliage.
            found=[q for q in row['objects'] if q['camera']==i]
            match=None
            summary["observations"]+=len(found)
            summary["persistent"]+=sum(q["hits"]>=3 for q in found)
            if found and targets:
                possible=list(targets.values())
                gates=np.array([max(4,.45*q['size']) for q in possible])
                cost=np.linalg.norm(np.array([t['center'] for t in possible])[:,None]-
                                    np.array([q['center'] for q in found])[None],axis=2)/gates[:,None]
                cost[cost>1]=1.e6
                for a,b in zip(*linear_sum_assignment(cost)):
                    if cost[a,b]>1:continue
                    summary["near_hull"]+=1
                    summary["persistent_near"]+=int(found[b]["hits"]>=3)
                    if list(targets)[a]==key and not targets[key]['partial']:
                        match=found[b]
                        matches.add((i,match['track']))
            if key not in targets:continue
            target=targets[key]
            if target['partial']:
                summary['partial']+=1
                continue
            if n==19 and (not preview or target['size']>preview['size']):
                preview=dict(camera=i,**target)
            group='resolved' if target['size']>=6 else 'small'
            summary[group]+=1
            if match:
                summary['paired_'+group]+=1
                if match['hits']>=3:votes+=1
        summary['multi']+=int(votes>=2)
        if n>=15:
            nominal=measures[0][n-15]
            supported=sum((o['camera'],o['track']) in matches for o in nominal['per_lens'])
            summary['confirmed']+=int(nominal['state']=='measured' and supported>=2)
        details.append(dict(frame=n,multi=votes,pairs=sorted(matches)))
    angles=[v['angle_deg'] for v in measures[0] if v['state']=='measured']
    flags=[v for v in measures[1] if v['active'] and v['n']>=18]
    pos=truth[key][:,:3]-eye
    ranges=np.linalg.norm(pos,axis=1)
    summary.update(total=23,available=len(angles),monitor_frames=15,after=12,
                   nominal_alerts=sum(v['active'] for v in measures[0]),shift_alerts=len(flags))
    metrics=dict(**item['plan'],counts=dict(summary),median_range_m=float(np.median(ranges)),
            elevations_deg=np.degrees(np.arcsin(pos[:,2]/ranges))[[0,-1]].tolist(),
            median_residual_deg=float(np.median(angles)) if angles else None,
            first_shift_s=flags[0]['t']-ts[18] if flags else None,preview=preview)
    return metrics,dict(nominal=measures[0],shifted=measures[1],matching=details)

def render(folder,data,source=None):
    W=236
    H=164
    canvas=Image.new('RGB',(W*6+148,H*5+209),'#101b25')
    pen=ImageDraw.Draw(canvas)
    def label(x,y,s,n=16,bold=False,color='#c1d1de'):
        face='segoeuib' if bold else 'segoeui'
        pen.text((x,y),s,font=ImageFont.truetype('C:/Windows/Fonts/'+face+'.ttf',n),fill=color)
    label(20,13,'MicaPlex    /    Observability through the circuit',30,True,'white')
    label(20,62,'Same 56 × 30 pixel crop size. Each panel uses the largest complete projection. A hidden aircraft can leave no visible trace.',17)
    label(20,92,'Counts show how many of 15 frames yielded a two-camera angle after association. Positions are simulated.',17)
    for idx,v in enumerate(data):
        x=139+(idx%6)*W
        y=166+(idx//6)*H
        if idx<6:label(x,128,v['phase'].capitalize(),19,True,'white')
        if idx%6==0:label(20,y+40,v['subject'],21,True,'#84dacc')
        raw,_=image((source or folder)/f'{idx:02d}.png')
        window=read_json(folder/f'{idx:02d}.json')
        assert zlib.crc32(raw)==window['rows'][19]['crc']
        p=v['preview']
        if p:
            u,h=np.rint(p['center']).astype(int)
            photo=Image.fromarray(lens_image(raw,p['camera'])[...,::-1])
            crop=photo.crop((u-28,h-15,u+28,h+15)).resize((224,120),Image.Resampling.NEAREST)
            canvas.paste(crop,(x,y))
        else:label(x,y,'No whole projection')
        amount=v['counts']['available']
        label(x,y+124,f"{v['median_range_m']:.0f} m",15)
        label(x+94,y+124,f"{amount} / 15",15,True,'#84dacc' if amount else '#f6b480')
        if p:label(x+172,y+124,f"cam{p['camera']}",15)
    canvas.save(folder/'Sightlines.png')

def score(folder,source=None):
    run=read_json(folder/'run.json')
    assert run['sha256']==read_json(folder/'plan.json')['sha256']
    assert run['sha256']['circuits.json']==hashlib.sha256((ROOT/'Data/circuits.json').read_bytes()).hexdigest()
    fleet=Fleet()
    metrics=[];total=collections.Counter()
    for index,record in enumerate(run['windows']):
        item=read_json(folder/f'{index:02d}.json')
        assert all(record[k]==v for k,v in item['plan'].items())
        if index==0:assert len(run['windows'])==30
        measured,detail=score_clip(item,fleet)
        metrics.append(measured)
        save_json(folder/f'{index:02d}.score.json',detail)
        total.update(measured['counts'])
        c=collections.Counter(measured['counts'])
        print(record['subject'],record['phase'],int(measured['median_range_m']),c['available'],c['confirmed'],c['nominal_alerts'],c['shift_alerts'])
    title=dict(totals=dict(total),clips=metrics,clips_with_alert=sum(x['first_shift_s'] is not None for x in metrics))
    render(folder,metrics,source)
    save_json(folder/'summary.json',title)
    print(total,title['clips_with_alert'])
if __name__=='__main__':
    name=sys.argv[1] if len(sys.argv)>1 else 'standard'
    assert name in ('standard','pair','detail','direct')
    score(out/name)
