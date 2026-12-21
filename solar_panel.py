"""View the three actual static UE frames at their native pixel scale."""
from solar_check import ROOT,read,lens_of,Fleet,Ground,footprint,np,sys
from night_report import OUT
from runway_views import font
from PIL import Image,ImageDraw
from io import BytesIO

def build(hour,test=False,subrows=False):
    roots=[ROOT/f'S4_sun{i}_{hour}' for i in range(3)]
    if subrows:roots=[roots[0],roots[2],ROOT/f'S5_sun3_{hour}']
    if test:roots=[roots[0]]*3
    if any(read(p/'state.json',{}).get('stage')!='complete' for p in roots):return
    paths=sorted(roots[0].glob('*_rotate'))
    assert len(paths)==5
    g=Ground()
    fleet=Fleet()
    width,height=480,184
    W=3*width+48
    labels=['No aircraft shadow','Original footprint','Sun projection']
    if subrows:labels=['No aircraft shadow','Single sample','Seven subrows']
    body=Image.new('RGB',(W,100+len(paths)*(height+8)),'#08131a')
    d=ImageDraw.Draw(body)
    credits={}
    for i,sub in enumerate(paths):
        t=read(sub/'trial.json')
        lens=lens_of(t,0)
        xyz,hits,_=footprint(g,fleet,sub,t)
        uv,ok=lens.project(np.concatenate((xyz,hits)))
        assert ok.all()
        lo,hi=uv.min(axis=0),uv.max(axis=0)
        x,y=np.rint(.5*(lo+hi)-.5*np.array([width,height])).astype(int)
        assert x>=0 and y>=0 and x+width<=lens.w and y+height<=lens.h
        print(t['actor'],np.round(hi-lo,1))
        for j,root in enumerate(roots):
            source=root/sub.name
            left,top=16+(width+8)*j,100+(height+8)*i
            m=read(source/'trial.json')
            def optics(r):
                return {k:v for k,v in r['lenses']['cam0'].items() if k not in ('format_t','solar_mode')}
            assert m['actor']==t['actor'] and optics(m)==optics(t)
            assert test or m['solar']==(j>=1 if subrows else j==2)
            if subrows and j==2:assert m['lenses']['cam0']['solar_mode']==2
            credits[m['maps']]=None
            frame=Image.open(source/'Camera0.png').convert('RGB')
            assert frame.width==lens.w and frame.height>lens.h
            body.paste(frame.crop((x,y,x+width,y+height)),(left,top))
            if j==0:
                d.rectangle((left,top,left+95,top+26),fill='#09151d')
                d.text((left+6,top+1),t['actor'],font=font(16,True),fill='white')
            if i==0:d.text((left,60),labels[j],font=font(21,True),fill='white')
    sun=t['weather']['sun_elevation']
    d.text((16,12),f'KDAB   /   Rotation    ·    {sun:.1f}° sun elevation    ·    Simulated    ·    Native pixels',
           font=font(25,True),fill='#91dfd7')
    lines=[]
    f=font(16,True)
    for s in credits:
        assert 'Google' in s
        lines.append('')
        for chunk in s.split(' '):
            if f.getlength(lines[-1]+' '+chunk)>W-42:lines.append('')
            lines[-1]+=' '+chunk
    final=Image.new('RGB',(W,body.height+26*len(lines)+16),'#08131a')
    final.paste(body)
    d=ImageDraw.Draw(final)
    for i,s in enumerate(lines):d.text((12,body.height+2+26*i),s,font=f,fill='white')
    buf=BytesIO()
    final.save(buf,format='PNG')
    prefix='Subrow' if subrows else 'Sun'
    out=ROOT/'SolarPanelTest.png' if test else OUT/f'{prefix}{hour}.png'
    out.write_bytes(buf.getvalue())
    print(out.name)
if __name__=='__main__':
    if '--test' in sys.argv:build(1500,True)
    else:
        for h in (1500,2270):
            build(h)
            build(h,subrows=True)
