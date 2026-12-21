"""Native-size frames for visual review, using one crop per instant across all three trials."""
from night_report import ROOT,OUT,export,read
from runway_views import font
from PIL import Image,ImageDraw
import numpy as np,csv
import daylight_check as dc
from io import BytesIO

def sheet(actor):
    paths=[ROOT/tag/f'00_{actor}_departure' for tag in [f'N4_rgb_runway{actor}',f'C5_vis0_{actor}',f'C5_vis1_{actor}']]
    if not all(read(p.parent/'state.json',{}).get('stage')=='complete' for p in paths):return
    with (OUT/'runway_arc.csv').open(encoding='utf-8-sig') as f:
        center=next(float(r['center_s']) for r in csv.DictReader(f) if r['actor']==actor and r['kind']=='departure')
    data=[list(dc.audit(p,actor,center)) for p in paths]
    w,h=536,236
    W=3*w+64
    H=116+3*(h+68)
    work=Image.new('RGB',(W,H),'#09151e')
    draw=ImageDraw.Draw(work)
    cyan='#91dfd7';white='#f3f9fc'
    label='Boeing 737-900ER' if actor=='B739' else 'Cessna 172P'
    draw.text((16,13),f'KDAB    /    MicaPlex      ·      {label}      /      Simulated runway visibility at 20h30 UTC',font=font(30,True),fill=cyan)
    draw.text((16,62),'Native pixels    /    Fixed crop in each row    /    Separate live runs    /    Same exposure and lens',font=font(23),fill=white)
    credits=set()
    rows=[]
    for i,(name,title) in enumerate([('Start','First capture'),('Camera0','Reference pose'),('End','Last capture')]):
        group=[a[i] for a in data]
        assert {r['frame'] for r in group}=={name}
        ys=[];xs=[]
        for p in paths:
            times=np.genfromtxt(p/'timestamps.csv',delimiter=',',names=True)['scene_s']
            stamp=[times[0],center,times[-1]][i]
            y,x=dc.silhouette(actor,stamp)[0]
            ys.extend(y);xs.extend(x)
        x=int(np.clip((max(xs)+min(xs)-w)/2,0,1280-w))
        y=int(np.clip((max(ys)+min(ys)-h)/2-24,0,720-h))
        assert x<=min(xs)<=max(xs)<x+w and y<=min(ys)<=max(ys)<y+h
        for j,(p,r) in enumerate(zip(paths,group)):
            t=read(p/'trial.json')
            credits.add(t['maps'])
            assert 'Google' in t['maps'] and t['progress']>=99.9
            top=116+(h+68)*i
            left=16+(w+16)*j
            frame=Image.open(p/(name+'.png')).convert('RGB')
            sy=y+(0 if i==1 else 280)
            assert frame.width==1280 and frame.height>=sy+h
            work.paste(frame.crop((x,sy,x+w,sy+h)),(left,top+42))
            draw.text((left,top),f"{title}    /    {r['range_m']:.0f} m",font=font(20,True),fill=white)
            draw.text((left+w,top),f"Fog {r['fog']:g}",font=font(20,True),fill=cyan,anchor='ra')
            rows.append(dict(**r,crop_left=x,crop_top=y,width=w,height=h,spread_ms=round(1000*np.ptp([s['scene_s'] for s in group]),3)))
    f=font(17,True)
    lines=[]
    for credit in sorted(credits):
        lines.append('')
        for token in credit.split():
            if f.getlength(lines[-1]+' '+token)>W-40:lines.append('')
            lines[-1]+=' '+token
    final=Image.new('RGB',(W,H+28*len(lines)+16),'#09151e')
    final.paste(work)
    d=ImageDraw.Draw(final)
    for i,s in enumerate(lines):d.text((12,H+28*i),s,font=f,fill=white)
    buf=BytesIO()
    final.save(buf,format='PNG')
    (OUT/f'Daylight{actor}.png').write_bytes(buf.getvalue())
    print(actor,'max timestamp difference',max(r['spread_ms'] for r in rows))
    return rows
if __name__=='__main__':
    dc.fleet=dc.Fleet()
    rows=[]
    for actor in ['B739','C172P']:rows.extend(sheet(actor) or [])
    if rows:export('daylight_crops.csv',rows)
