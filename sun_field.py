"""Read static six-eye captures and profile the bright disk where it lands in each camera."""
from veil_check import ROOT,read,export,lens_of,axes,np
from night_report import OUT
from PIL import Image,ImageDraw
from runway_views import font
from io import BytesIO

def sample(data,eye):
    lens=lens_of(data,eye)
    w=data['weather']
    sun=axes(w['sun_azimuth'],w['sun_elevation'])[0]
    return lens.project(sun+lens.eye)

def run():
    files=[ROOT/f'E5_disk{i}' for i in range(5)]
    files=[p/'00_B739_ring' for p in files if read(p/'state.json',{}).get('stage')=='complete']
    if not files:return
    trials=[read(p/'trial.json') for p in files]
    pos=[sample(trials[0],eye) for eye in range(6)]
    assert [i for i,(uv,ok) in enumerate(pos) if ok]==[0,1,2,5]
    frames=[0,1,2,5]
    w,h=280,158
    W,H=64+(w+12)*5,171+(h+62)*4
    bg='#08151e';cyan='#94e1d6';white='#f1f7ff'
    canvas=Image.new('RGB',(W,H),bg)
    d=ImageDraw.Draw(canvas)
    d.text((20,13),'MicaPlex    /    Solar disk response across four views',font=font(33,True),fill=white)
    d.text((20,69),'Simulated    ·    190° equisolid    ·    Native pixels    ·    Values below each crop count bright pixels and report the surrounding glow.',font=font(20),fill=cyan)
    rows=[]
    credits=set()
    for r,eye in enumerate(frames):
        u,v=pos[eye][0]
        sy,sx=round(v)-h//2,round(u)-w//2
        assert 0<=sy<=1024-h and 0<=sx<=1024-w
        y,x=np.ogrid[sy:sy+h,sx:sx+w]
        rr=np.hypot(x-u,y-v)
        for j,(p,t) in enumerate(zip(files,trials)):
            credits.add(t['maps'])
            uv,ok=sample(t,eye)
            assert ok and np.allclose(uv,[u,v],atol=.002)
            ev=t['disk_ev'];wing=t['veil']
            src=Image.open(p/f'Camera{eye}.png').convert('RGB')
            cut=src.crop((sx,sy,sx+w,sy+h))
            lum=np.asarray(cut)@[.2126,.7152,.0722]
            if j==0:reference=lum
            baseline=np.median(lum[(rr>=21)&(rr<25)])
            count=int(((rr<20)&(lum>=245)).sum())
            core=(rr<4)
            mass=np.maximum(lum-baseline,0)*core
            assert mass.sum()>1
            error=np.hypot(np.sum(mass*(x-u)),np.sum(mass*(y-v)))/mass.sum()
            def avg(a,b):return float(np.mean(lum[(rr>=a)&(rr<b)]))
            outer=float(np.mean(np.abs(lum-reference)[rr>=32]))
            glow=avg(2,5)-baseline
            rows.append(dict(run=p.parent.name,eye=eye,stops=ev,scatter=round(wing,4),
                solar_x=round(u,3),solar_y=round(v,3),bright_px=count,peak=round(float(np.max(lum[core])),3),
                centroid_error_px=round(float(error),3),core_luma=round(avg(0,2),3),
                surrounding_excess=round(float(glow),3),far_excess=round(float(avg(5,9)-baseline),3),
                outer_mae=round(outer,4),fps=round(t['stats']['delivery_fps'],2)))
            left=56+j*(w+12);top=171+r*(h+62)
            if not r:
                d.text((left,123),f"{ev:+g} EV   /   {wing*100:.1f}% scatter",font=font(21,True),fill=white)
            if j==0:d.text((16,top+61),f'{eye:02d}',font=font(20,True),fill=cyan)
            canvas.paste(cut,(left,top))
            d.text((left,top+h+8),f'{count} px     /     {glow:+.1f} levels',font=font(21,True),fill=white)
    export('sun_field.csv',rows)
    for k in range(len(files)):
        q=[r for r in rows if r['run']==files[k].parent.name]
        print(q[0]['run'],'bright', [r['bright_px'] for r in q],'glow',[r['surrounding_excess'] for r in q],'max error',max(r['centroid_error_px'] for r in q))
    if len(files)<5:return
    f=font(17,True)
    lines=[]
    for credit in sorted(credits):
        assert 'Google' in credit
        lines.append('')
        for token in credit.split():
            if f.getlength(lines[-1]+' '+token)>W-40:lines.append('')
            lines[-1]+=' '+token
    final=Image.new('RGB',(W,H+28*len(lines)+84),bg)
    final.paste(canvas)
    d=ImageDraw.Draw(final)
    d.text((20,H+4),'Bright pixels reach 245 of 255 in luma within 20 px of the sun. Glow compares the 2–5 px band to the local sky 21–25 px away.',font=font(19),fill=cyan)
    for i,s in enumerate(lines):d.text((16,H+52+28*i),s,font=f,fill=white)
    buf=BytesIO()
    final.save(buf,format='PNG')
    (OUT/'SunField.png').write_bytes(buf.getvalue())

if __name__=='__main__':run()
