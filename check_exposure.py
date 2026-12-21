"""Post-capture response tests. No fitted truth enters vision, only this numerical check."""
from exposure_study import ID,WIDTH,EDGE,plan
from sequence import locations,frames
from sitegeo import read_json,save_json,np
from study_images import image,lens_image
from optics import lens_from_record
from score_motion import project_hull
from airframe_pose import envelope
from PIL import Image,ImageDraw,ImageFont

def to_light(a):
    v=a/255.
    y=np.where(v<=.04045,v/12.92,((v+.055)/1.055)**2.4)
    p=2.51-2.43*y
    q=.59*y-.03
    return (q+np.sqrt(q*q+4*p*.14*y))/(2*p)
def to_display(x):
    y=(x*(2.51*x+.03)/(x*(2.43*x+.59)+.14)).clip(0,1)
    return 255*np.where(y<=.0031308,y*12.92,1.055*y**(1/2.4)-.055)

def compare_temporal(cuts):
    p=np.stack(cuts[:9]).astype(float)
    support=(np.ptp(p,axis=0).max(axis=-1)>=10)&(p.max(axis=(0,3))<249)
    assert support.sum()>10
    ref=to_display(to_light(p[:,support]).mean(0))
    errors={}
    for j,label in [(4,'instant'),(9,'three'),(10,'five'),(11,'nine'),(12,'fifteen')]:
        dx=np.abs(cuts[j][support]-ref)
        errors[label]=dict(mean=float(dx.mean()),p95=float(np.percentile(dx,95)),peak=float(dx.max()))
    repeat=np.abs(cuts[19].astype(float)-cuts[4])
    return dict(moving_px=int(support.sum()),repeat_mae=float(repeat.mean()),error_levels=errors)

def check_noise(images):
    # Two draws around the same clean signal, plus the identical-key repeat.
    ref,a,b,repeat=images
    y=to_light(ref)
    # Retain well-exposed signals down to 23 photoelectrons in this test.
    good=((y>.02)&(y<1.0)).all(axis=-1)
    assert good.sum()>20000,'insufficient unclipped sky region'
    ya,yb=to_light(a)[good],to_light(b)[good]
    sigma=np.sqrt(1150*y[good]+3.**2)/1150
    norm=(ya-yb)/(np.sqrt(2)*sigma)
    delta=np.abs(a.astype(float)-repeat)
    return dict(n=len(norm),mean=float(norm.mean()),rms=float(np.sqrt(np.mean(norm**2))),
                repeat_mae=float(delta.mean()),rgb_corr=float(np.abs(np.triu(np.corrcoef(norm.T),1)).max()))

def audit():
    config,folder,out=locations(ID)
    times,rows,clips=plan()
    job=read_json(config)
    assert job['times']==times and job['exposures']==rows and job['edge']==EDGE
    schedule=list(frames(ID))
    stats={}
    width=344
    canvas=Image.new('RGB',(4*width+5*18,706),'#101b25')
    pen=ImageDraw.Draw(canvas)
    def label(x,y,s,n=18,color='#cee0eb',bold=False):
        face='segoeuib' if bold else 'segoeui'
        pen.text((x,y),s,font=ImageFont.truetype('C:/Windows/Fonts/'+face+'.ttf',n),fill=color)
    label(18,15,'MicaPlex    /    Exposure and motion',30,'white',True)
    label(18,62,'Equal gain and midpoint within each row. Crops enlarged with nearest pixels. The 72 ms setting exaggerates motion.',18)
    for j,name in enumerate(['Instantaneous','16 ms   /   5 samples','72 ms   /   15 samples','16 ms   /   added noise']):
        label(18+(width+18)*j,106,name,18,'#84dacc',True)
    for row,clip in enumerate(clips):
        key=clip['subject']
        first=clip['first']
        meta=schedule[first+4][0]
        actual=meta['aircraft'][key]
        shape=envelope(key,actual,np.asarray(read_json('Data/gear.json')[key]['hull']))
        boxes={}
        for i in range(6):
            projection=project_hull(lens_from_record(meta,i),actual,shape)
            if projection and not projection['partial'] and projection['size']>=8:
                boxes[i]=projection
        cuts={i:[] for i in boxes}
        sky={i:[] for i in range(6)}
        for j in range(20):
            atlas,_=image(schedule[first+j][1])
            for i,v in boxes.items():
                u,w=np.rint(v['center']).astype(int)
                crop=lens_image(atlas,i)[w-30:w+30,u-43:u+43]
                assert crop.shape==(60,86,3)
                cuts[i].append(crop.copy())
            if j in [4,15,16,17]:
                for i in range(6):
                    eye=lens_image(atlas,i)
                    assert not eye[:44,:44].any()
                    sky[i].append(eye[160:300,380:780].copy())
        temporal={i:compare_temporal(a) for i,a in cuts.items()}
        noise={i:check_noise(a) for i,a in sky.items()}
        stats[key]=dict(temporal=temporal,noise=noise)
        best=max(boxes,key=lambda i:boxes[i]['size'])
        print(key,best,temporal[best],noise[best])
        for j,src in enumerate([4,14,12,18]):
            crop=Image.fromarray(cuts[best][src][...,::-1])
            canvas.paste(crop.resize((344,240),Image.Resampling.NEAREST),(18+(width+18)*j,144+row*280))
        label(18,388+row*280,f"{key}    /    cam{best}    /    {clip['center_s']:.2f} s    /    original crop 86 × 60 pixels",16)
    canvas.save(out/'Shutter.png')
    save_json(out/'response_check.json',stats)
    for stats_row in stats.values():
        for c in stats_row['temporal'].values():
            err=c['error_levels']
            assert err['nine']['mean']<1.5 and err['nine']['mean']<err['instant']['mean'],c
            assert c['repeat_mae']<.5
        for c in stats_row['noise'].values():
            assert c['n']>20000 and .96<c['rms']<1.04 and abs(c['mean'])<.02 and c['rgb_corr']<.025 and c['repeat_mae']<.5,c

if __name__=='__main__':audit()
