"""Matched-pose geometry checks. The crop centers come solely from known trajectories."""
import cv2
import numpy as np
from flight import Fleet
from optics import axes,lens_from_record
from sitegeo import save_json
from runway_views import credited,snap,attribution
from runway_views import font
from PIL import Image,ImageDraw
from night_report import ROOT,OUT,read,export

CASES=[0.,6.8,12.,18.,20.,20.8,22.,24.,25.,28.,36.]
def capture(a,sub,restart,stamp):
    from overnight import replay,wait_ready,status
    from rooftop_trials import get_eye
    fleet=Fleet()
    directory=a.out/'DepthChecks'
    directory.mkdir(exist_ok=False)
    records=[]
    for index,offset in enumerate(CASES):
        target=fleet.event('B739','liftoff')+offset
        status(a,'depth still',at=offset)
        replay(target,0.)
        frame=wait_ready(a,sub,target,stamp)
        meta=frame.meta
        assert meta['rate']==0 and abs(meta['time_s']-target)<.002
        assert meta['shutter_samples']==1 and len(meta['cameras'])==6
        assert meta['grid']==a.grid and meta['cube']==a.cube
        if a.parallax:assert 'fleet_reprojected' in meta
        rec=dict(offset=offset,seconds=meta['time_s'],shared=meta.get('fleet_reprojected',False),
                 edge=meta['edge'],cameras=meta['cameras'],credits=attribution(meta),
                 sun_lux=meta['weather']['sun_lux'],fog=meta['weather']['fog_density'],eyes={})
        for eye,b in regions(rec,fleet).items():
            img=get_eye(frame,eye)
            file=f'pose{index:02d}_cam{eye}.png'
            snap(directory/file,credited(img,meta))
            rec['eyes'][str(eye)]=dict(file=file,**b)
        assert rec['eyes']
        records.append(rec)
        save_json(directory/'poses.json',records)
    replay(restart,0.)
    return wait_ready(a,sub,restart,stamp)

def regions(rec,fleet):
    pose=fleet.at(float(rec['seconds']))['B739']
    obj=pose[:3]+axes(*pose[3:])[2]*4.7
    result={}
    for eye in range(6):
        lens=lens_from_record(rec,eye,True)
        uv,ok=lens.project(obj)
        if not ok:continue
        # Sample the entire swept envelope, including the outer wingtips.
        distance=float(np.linalg.norm(obj-lens.eye))
        half=int(np.ceil(.58*lens.w*32/distance))+3
        x,y=np.round(uv).astype(int)
        if not (half<=x<lens.w-half and half<=y<lens.h-half):continue
        if np.linalg.norm(uv-lens.center)+half*1.415>lens.radius:continue
        result[eye]=dict(x=int(x),y=int(y),half=half,distance=distance,offaxis=float(np.linalg.norm(uv-lens.center)/lens.radius))
    return result

def load_eye(folder,rec,eye):
    b=rec['eyes'][eye]
    src=cv2.imdecode(np.frombuffer((folder/b['file']).read_bytes(),np.uint8),cv2.IMREAD_COLOR)
    h=rec['cameras'][f'cam{eye}']['height']
    assert src.shape[0]>h and src.shape[1]==rec['edge']
    return src[:h]

def crop(frame,b):
    y,x,r=b['y'],b['x'],b['half']
    return frame[y-r:y+r+1,x-r:x+r+1]

def diagnostics(a,b):
    # Compare fixed regions. No alignment, brightness adjustment, or object extraction.
    a=a.astype('f');b=b.astype('f')
    err=np.abs(a-b)
    def activity(frame):
        g=cv2.cvtColor(frame,cv2.COLOR_BGR2GRAY)
        return float(np.sum(np.abs(np.diff(g,axis=1))))+float(np.sum(np.abs(np.diff(g,axis=0))))
    return dict(mae=round(float(err.mean()),4),p99=round(float(np.percentile(err,99)),3),
                peak=int(err.max()),pct_above_8=round(float(100*(err.max(axis=2)>8).mean()),3),
                reference_variation=round(activity(a),2),test_variation=round(activity(b),2))

def compare(paths=None,filename='depth_comparison.csv'):
    if paths is None:paths=[ROOT/f'J_rigfilm1024_{i}'/'DepthChecks' for i in range(2)]
    scans=[read(d/'poses.json',[]) for d in paths]
    if any(len(s)!=len(CASES) for s in scans):return []
    rows=[]
    for offset,left,right in zip(CASES,*scans,strict=True):
        assert not left['shared'] and left['offset']==right['offset']==offset
        for key in ('seconds','edge','sun_lux','fog'):
            assert np.isclose(left[key],right[key],atol=1e-5,rtol=0)
        assert left['eyes'].keys()==right['eyes'].keys()
        for i in left['eyes']:
            for key in ('forward','up','right','enu','fov','ev','f_px','cx','cy','projection','height','electrons',
                        'sigma_center_px','sigma_rim_px','falloff_ev','fringe_px','k','fit'):
                p,q=[r['cameras']['cam'+i][key] for r in (left,right)]
                assert np.allclose(p,q,atol=1e-5,rtol=0)
            ref,alt=[load_eye(folder,rec,i) for folder,rec in zip(paths,[left,right])]
            b=left['eyes'][i]
            assert all(b[k]==right['eyes'][i][k] for k in ('x','y','half'))
            stats=diagnostics(crop(ref,b),crop(alt,b))
            rows.append(dict(offset=offset,eye=i,mode='reprojected' if right['shared'] else 'independent',
                             x=b['x'],y=b['y'],size=2*b['half']+1,distance_m=round(b['distance'],3),
                             offaxis=round(b['offaxis'],3),**stats,
                             frame_mae=round(float(cv2.absdiff(ref,alt).mean()),5)))
    export(filename,rows)
    return rows

def split_checks():
    rows=[]
    for width in [896,768,640]:
        paths=[ROOT/f'J3_rigfilm1024_{i}'/'DepthChecks' for i in [1024,width]]
        records=compare(paths,f'split_{width}.csv')
        if not records:continue
        assert all(r['mode']=='independent' for r in records)
        for r in records:rows.append(dict(fleet_cube=width,**r))
        # A numeric row contains aggregate errors only. Resolve the matching
        # raw pose and eye from each run for the visual comparison.
        panels=[]
        for a,b in zip(*(read(p/'poses.json') for p in paths),strict=True):
            if a['offset'] not in (0.,12.,18.,20.8,24.,36.):continue
            eye=min(a['eyes'],key=lambda i:a['eyes'][i]['offaxis'])
            assert a['offset']==b['offset'] and eye in b['eyes'] and not b['shared']
            panels.append((a,b,eye))
        assert len(panels)==6
        review_panel(paths,panels,OUT/f'Split{width}.png',('Native 1024',f'Independent {width}'))
        print(width,len(records),round(sum(r['mae'] for r in records)/len(records),4),
            round(sum(r['test_variation'] for r in records)/sum(r['reference_variation'] for r in records),4))
    if rows:export('split_detail.csv',rows)
    return rows

def review_panel(paths,records,output,headings):
    # Fixed 80-pixel windows, enlarged by nearest-neighbour for inspection.
    # Credits are copied from both input captures without any truncation.
    n=len(records)
    page=Image.new('RGB',(1056,80+n*340),'#10181f')
    g=ImageDraw.Draw(page)
    for x,label in zip((22,230,651),('Boeing 737-900ER',*headings)):
        g.text((x,21),label,font=font(20,True),fill='white')
    y=64
    credit_strings=[]
    for left,right,i in records:
        b=left['eyes'][i]
        label=f"Cam {i}   /   +{left['offset']:g} s"
        g.text((22,y+113),label,font=font(20,True),fill='#88ded4')
        g.text((22,y+148),f"{b['distance']:.0f} m",font=font(18),fill='white')
        g.text((22,y+177),'4× pixel view',font=font(16),fill='#bcccd6')
        for x,folder,rec in zip((230,651),paths,[left,right]):
            frame=load_eye(folder,rec,i)
            region=frame[b['y']-40:b['y']+40,b['x']-40:b['x']+40]
            assert region.shape==(80,80,3)
            page.paste(Image.fromarray(region[:,:,::-1]).resize((320,320),Image.Resampling.NEAREST),(x,y))
            if rec['credits'] not in credit_strings:credit_strings.append(rec['credits'])
        y+=340
    face=font(15,True)
    lines=[]
    for credit in credit_strings:
        line=''
        for word in credit.split(' '):
            if face.getlength(line+' '+word)>1000:
                lines.append(line)
                line=''
            line+=' '+word
        lines.append(line)
    canvas=Image.new('RGB',(page.width,page.height+len(lines)*25+15),'#10181f')
    canvas.paste(page)
    pen=ImageDraw.Draw(canvas)
    for j,line in enumerate(lines):pen.text((18,page.height+j*25),line,font=face,fill='white')
    canvas.save(output)

def depth_panel():
    paths=[ROOT/f'J_rigfilm1024_{i}'/'DepthChecks' for i in range(2)]
    a,b=[read(p/'poses.json') for p in paths]
    pairs=[]
    for j,(x,y) in enumerate(zip(a,b)):
        if not y['shared'] or y['offset']<17:continue
        eye=min(x['eyes'],key=lambda i:x['eyes'][i]['offaxis'])
        pairs.append((x,y,eye))
    if pairs:review_panel(paths,pairs[:5],OUT/'FleetDepth.png',('Independent views','Reprojected aircraft'))

def grid_test():
    paths=[ROOT/f'R_fps1024_1024_{j}/00_B739_ring' for j in (1,2)]
    recs=[]
    fleet=Fleet()
    for p in paths:
        t=read(p/'trial.json')
        r=dict(offset=6.8,seconds=fleet.event('B739','liftoff')+6.8,edge=t['edge'],cameras=t['lenses'],credits=t['maps'])
        r['eyes']={str(i):dict(file=f'Camera{i}.png',**b) for i,b in regions(r,fleet).items()}
        recs.append(r)
    records=[(*recs,i) for i in recs[0]['eyes']]
    for a,b,i in records:
        patch=[crop(load_eye(p,r,i),r['eyes'][i]) for p,r in zip(paths,(a,b))]
        assert diagnostics(patch[0],patch[0])['peak']==0
        print(i,diagnostics(*patch))
    review_panel(paths,records,OUT/'RingSampling.png',('One ray per pixel','Four rays per pixel'))

def planning():
    ref=read(ROOT/'R_fps1024_1024_1/00_B739_ring/trial.json')
    fleet=Fleet()
    for offset in CASES:
        rec=dict(edge=ref['edge'],cameras=ref['lenses'],seconds=fleet.event('B739','liftoff')+offset)
        regions_at=regions(rec,fleet)
        assert regions_at,offset
        print(offset,[(i,b['x'],b['y'],b['half']) for i,b in regions_at.items()])
if __name__=='__main__':
    planning()
    pairs=compare()
    print(len(pairs),'matched pairs')
    if pairs:depth_panel()
