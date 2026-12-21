"""Matched input checks, per-phase support, angular availability and representative crops."""
from sitegeo import ROOT,read_json,save_json,np
from study_images import image,lens_image
from PIL import Image,ImageDraw,ImageFont
from collections import Counter
from runway_pair import ready,approach
import zlib,sys

base=ROOT/'Results/Approach'
names=dict(network='Appearance filter',motion='Motion > 8',sensitive='Motion > 2',paired='Appearance or paired motion')

def summarize(src,key):
    folder=src/key
    record=read_json(folder/'run.json')
    assert record['sha256']==read_json(folder/'plan.json')['sha256']
    summary=read_json(folder/'summary.json')
    detail=Counter()
    phases={}
    inference=[]
    angle=[]
    fleet=read_json('Data/circuits.json')['tracks']
    nearest=None
    for i,clip in enumerate(summary['clips']):
        data=read_json(folder/f'{i:02d}.json')
        reference=read_json(src/'network'/f'{i:02d}.json')
        assert data['calibration']==reference['calibration'] and ready(data['calibration'],True,approach)
        a=data['rows']
        if src!=base:
            t=np.array([r['t'] for r in a])
            period=fleet[clip['subject']]['period']
            assert np.max(np.diff(t))<.35 and np.min(np.diff(t))>0
            # Check cyclic separation against every original captured period of this subject.
            for j in range(i//6*6,i//6*6+6):
                w=read_json(base/f'{j:02d}.json')
                assert w['plan']['subject']==clip['subject']
                prev=np.array([q['t'] for q in w['history']+w['rows']])
                gap=float(np.min(abs((t[:,None]-prev+period/2)%period-period/2)))
                nearest=min(gap,nearest) if nearest is not None else gap
                assert gap>.4,(i,j,gap)
        assert len(a)==30
        for n,(r,other) in enumerate(zip(a,reference['rows'],strict=True)):
            for k in ('serial','t','frame','skip','crc','keys','crc_y'):assert r.get(k)==other.get(k)
            assert n==0 or r['serial']==a[n-1]['serial']+1+r['skip']
            if n>=7:inference.append(r['inference_ms'])
            detail['all']+=len(r['objects'])
            detail['motion_only']+=sum(o.get('route')=='paired_motion' for o in r['objects'])
            detail['withheld']+=len(r['withheld'])
        score=read_json(folder/f'{i:02d}.score.json')
        assert len(score['nominal'])==15
        assert score['nominal'][:3]==score['shifted'][:3]
        for nr,sr in zip(score['nominal'],score['shifted'],strict=True):
            assert nr['state']==sr['state'] and nr['views']==sr['views']
            for u,v in zip(nr['per_lens'],sr['per_lens'],strict=True):
                assert all(u[q]==v[q] for q in ('observed_px','camera','track','votes'))
            if nr['state']=='measured':angle.append(nr['angle_deg'])
        phases.setdefault(clip['phase'],Counter()).update(clip['counts'])
    c=Counter(summary['totals'])
    assert len(angle)==c['available'] and c['observations']==detail['all'] and c['monitor_frames']==450
    assert c['confirmed']<=c['available']
    result=dict(phases=phases,counts=c,extra=detail,clips_with_offset_alert=summary['clips_with_alert'],
               unmatched=c['observations']-c['near_hull'],persistent_unmatched=c['persistent']-c['persistent_near'],
               median_ms=float(np.median(inference)),p95_ms=float(np.percentile(inference,95)),
               median_angle_deg=float(np.median(angle)) if angle else None,
               separation_from_development_s=nearest)
    print(src.name,key,c['available'],c['confirmed'],c['nominal_alerts'],c['shift_alerts'],result['unmatched'],result['median_ms'])
    return result

def report(src):
    keys=list(names) if src==base else ['network','paired']
    data={k:summarize(src,k) for k in keys}
    acq=read_json(src/'run.json')
    timing=dict(median_hz=float(np.median([v['hz'] for v in acq['windows']])),skip=sum(v['skipped'] for v in acq['windows']))
    print(timing)
    save_json(src/'comparison.json',dict(results=data,timing=timing))
    return data

def chart(groups):
    width=1550
    height=194+sum(111+len(v)*58 for v in groups.values())+320
    page=Image.new('RGB',(width,height),'#0d1721')
    p=ImageDraw.Draw(page)
    def label(x,y,t,n=20,color='#c1d2dd',bold=False,anchor='lm'):
        path='C:/Windows/Fonts/'+('segoeuib' if bold else 'segoeui')+'.ttf'
        p.text((x,y),t,font=ImageFont.truetype(path,n),anchor=anchor,fill=color)
    label(42,53,'MicaPlex    /    Can the rig hold a distant track?',38,'white',True)
    label(43,110,'Each cell counts frames with two associated observations near the simulated aircraft. Five aircraft × 15 frames per phase.',22)
    label(43,145,'Two 30° views and four 190° fisheyes share one optical center. The last column counts all proposals outside a one-to-one gate.',19)
    y=184
    for src,strategies in groups.items():
        heading={base:'Development frames',base/'transfer0':'New times   /   clean',base/'transfer8000':'New times   /   sensor noise'}[src]
        label(43,y+27,heading,20,'white',True)
        xs=[426+131*i for i in range(6)]
        for x,t in zip(xs,strategies['network']['phases']):label(x,y+27,t.capitalize(),19,anchor='mm')
        label(1260,y+27,'Total / 450',19,anchor='mm')
        label(1421,y+27,'Unmatched',19,anchor='mm')
        y+=61
        for key,v in strategies.items():
            label(43,y+22,names[key],20)
            for x,c in zip(xs,v['phases'].values()):
                f=c['confirmed']/75.
                color=tuple(round(a+f*(b-a)) for a,b in zip([31,45,57],[19,109,103]))
                p.rounded_rectangle((x-61,y,x+61,y+46),radius=5,fill=color)
                label(x,y+22,str(c['confirmed']),23,'white',True,'mm')
            label(1260,y+22,str(v['counts']['confirmed']),24,'#85dfc9',True,'mm')
            label(1421,y+22,f"{v['unmatched']} / {v['counts']['observations']}",19,anchor='mm')
            y+=58
        y+=50
    label(43,y+3,'Recorded sensor crops    /    nearest-neighbor enlargement, identical 48 × 30 px windows',21,'white',True)
    y+=34
    cols=6
    for i,idx in enumerate([1,3,8,15,22,29]):
        clip=read_json(base/'paired/summary.json')['clips'][idx]
        w=read_json(base/f'{idx:02d}.json')
        im,_=image(base/f'{idx:02d}.png')
        assert zlib.crc32(im)==w['rows'][19]['crc']
        a=clip['preview']
        x,z=np.rint(a['center']).astype(int)
        pic=Image.fromarray(lens_image(im,a['camera'])[...,::-1])
        crop=pic.crop((x-24,z-15,x+24,z+15)).resize((240,150),Image.Resampling.NEAREST)
        left=43+i*245
        page.paste(crop,(left,y))
        label(left+1,y+174,clip['subject']+'   /   '+clip['phase'],18,'white')
        label(left+1,y+203,f"{clip['median_range_m']/1000:.2f} km   •   {a['size']:.1f} px span",17)
    label(43,y+257,'Geometric proximity is a proxy. These trials share the same simulated flight paths and scenery. They do not validate operation on real sensors.',18)
    page.save(base/'Comparison.png')

if __name__=='__main__':
    folders=[base] if '--dev' in sys.argv else [base,base/'transfer0',base/'transfer8000']
    chart({src:report(src) for src in folders})
