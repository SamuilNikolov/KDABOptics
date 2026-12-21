"""Same-view six-sensor test of point and integrated pixel responses."""
from study_images import *
from learn import visible,assign
from proposals import Classifier,ImageTracker
from PIL import Image,ImageDraw,ImageFont
from collections import Counter

def light_lookup():
    v=np.arange(256,dtype='f')/255.
    y=np.where(v<.04045,v/12.92,((v+.055)/1.055)**2.4)
    a,b=2.51-2.43*y,.03-.59*y
    return (-b+np.sqrt(b*b+.56*a*y))/(2*a)

def rebin(im):
    # Undo sRGB and the scene tone response, sum in the linear domain.
    # Saturation cannot be inverted. Exclude the affected camera sites.
    x=cv2.resize(light_lookup()[im],(1024,1024),interpolation=cv2.INTER_AREA)
    y=np.clip(x*(2.51*x+.03)/(x*(2.43*x+.59)+.14),0,1)
    v=np.where(y<.0031308,12.92*y,1.055*y**(1/2.4)-.055)
    ok=cv2.resize((im.max(2)>=254).astype('f'),(1024,1024),interpolation=cv2.INTER_AREA)==0
    return np.round(v*255).astype('uint8'),ok

def score(study,model):
    _,folder,out=locations(study)
    tracker=ImageTracker(model)
    rows=[]
    for meta,path in frames(study):
        atlas,crc=image(path)
        rows.append(dict(i=meta['frame'],crc=crc,proposals=tracker.step(atlas)))
    save_json(out/'image_tracks.json',rows)
    inventory_rows=inventory(study)
    observed=set()
    support=set()
    stats=Counter()
    for row,truth in zip(rows,inventory_rows,strict=True):
        assert row['crc']==truth['png_crc32']
        if row['i']<7:continue
        targets=visible(truth)
        hits=row['proposals']
        pairs=assign(targets,hits)
        stats.update(dict(unmatched=len(hits)-len(pairs),frames=1))
        for k,t in enumerate(targets):
            key=(row['i'],t['id'],t['camera'])
            support.add(key)
            if k in pairs:observed.add(key)
    return dict(stats,supported=len(support),matched=len(observed)),support,observed,inventory_rows

def main():
    cnn=Classifier()
    fields=['point','quad','sub','reference']
    result={}
    ref=None
    for key in fields[:2]:
        scores,support,measured,rows=score('pixel_'+key,cnn)
        if key=='point':
            ref=support
            base=rows
        result[key]=dict(scores,baseline_support=len(ref),matched_in_baseline=len(measured&ref),
            retained_support=len(support&ref))
    err={}
    subsets=['projected','scene','detail']
    streams=[frames('pixel_'+k) for k in fields]
    y,x=np.ogrid[-511.5:512.,-511.5:512.]
    inner=(x*x+y*y)<510**2
    for i in range(4):
        atlas=[]
        records=[]
        for stream in streams:
            meta,path=next(stream)
            atlas.append(image(path)[0])
            records.append(meta)
        for record in records:
            assert record['time_s']==records[0]['time_s'] and record['aircraft']==records[0]['aircraft']
            assert record['cube']==1536
            for key,c in record['cameras'].items():
                for name in ['enu','forward','right','up','k','ev','fov']:
                    assert c[name]==records[0]['cameras'][key][name]
        assert [r['grid'] for r in records]==[1,2,1,2]
        for cam in range(6):
            centre,quad,sub,hi=[lens_image(a,cam) for a in atlas]
            paired,ok1=rebin(sub)
            ref,ok2=rebin(hi)
            ok=ok1&ok2&inner
            projected=np.zeros_like(ok)
            for t in base[i]['targets']:
                if t['camera']!=cam:continue
                u,v,a,b=np.rint(t['box']).astype(int)
                projected[max(0,v-1):b+2,max(0,u-1):a+2]=True
            g=cv2.cvtColor(ref,cv2.COLOR_BGR2GRAY).astype('f')
            detail=cv2.magnitude(cv2.Sobel(g,-1,1,0),cv2.Sobel(g,-1,0,1))>40.
            for name,pic,goal in [('single_vs_16',centre,ref),('four_vs_16',quad,ref),('four_vs_paired',quad,paired)]:
                d=cv2.absdiff(pic,goal).max(2)
                for k,mask in zip(subsets,[ok&projected,ok,ok&detail]):
                    counter=err.setdefault((name,k),np.zeros(256,dtype='int64'))
                    counter+=np.bincount(d[mask],minlength=256)
    result['differences']={}
    for (name,k),hist in err.items():
        result['differences'].setdefault(name,{})[k]=dict(count=int(hist.sum()),mean=float(hist@np.arange(256)/hist.sum()),
            p99=int(np.searchsorted(hist.cumsum(),hist.sum()*.99)),over_two=int(hist[3:].sum()))
    d=result['differences']
    assert d['four_vs_paired']['scene']['p99']<=2,d
    result['notes']='Matched scene times and geometry. Four frames for pixel error. Maximum absolute channel difference per unclipped interior pixel. The 16-sample estimate shares the source cube. Nine scored frames for image proposals. Six lenses have a common optical centre.'
    save_json('Results/Studies/pixel_response.json',result)
    print(result)
    sheet=Image.new('RGB',(1740,936),'#0b1a27')
    draw=ImageDraw.Draw(sheet)
    def text(x,y,t,size=19,bold=False,col='#e2eef9'):
        font=ImageFont.truetype('C:/Windows/Fonts/segoeui'+('b' if bold else '')+'.ttf',size)
        draw.text((x,y),t,font=font,fill=col)
    text(40,28,'KDAB     /     MICAPLEX      •      OPTICAL SAMPLING',20,True,'#52dfce')
    text(40,67,'How much light falls inside one pixel?',38,True)
    text(42,124,'Six 1024 px fisheyes on one 1536 px cube. All crops use the same simulated instant and exposure.',21)
    item=next(t for t in base[0]['targets'] if t['camera']==0 and t['id']=='A320neo')
    px,py=np.rint(item['center']).astype(int)
    for j,(label,name) in enumerate([('Centre ray','point'),('2 × 2 integrated','quad'),('4 × 4 estimate','reference')]):
        left=42+560*j
        img=image(locations('pixel_'+name)[1]/'0000.png')[0]
        view=lens_image(img,0)
        if j==2:view=rebin(view)[0]
        view=Image.fromarray(view[:,:,::-1])
        text(left,179,label,24,True)
        sheet.paste(view.crop((px-38,py-20,px+38,py+20)).resize((532,280),0),(left,225))
        sheet.paste(view.crop((367,589,500,651)).resize((532,248),0),(left,527))
    text(42,799,'A320neo at 10.29 s above, foreground detail below. Enlarged pixels reveal what changes when the sensor integrates light.',20)
    a,b=[d[k]['detail']['mean'] for k in ['single_vs_16','four_vs_16']]
    text(42,839,f'Mean edge error against the 16-sample estimate fell from {a:.2f} to {b:.2f} levels out of 255.',23,True,'#61e4cc')
    text(42,883,'The estimate shares the cube and scene. It tests pixel integration only. The physical camera response is still unknown.',19,col='#a9c1d6')
    sheet.save(ROOT/'Results/PixelResponse.png')

if __name__=='__main__':main()
