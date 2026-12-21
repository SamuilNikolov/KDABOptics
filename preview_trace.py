"""Plot the measured age and repeat pattern of completed live rig trials."""
from PIL import Image,ImageDraw
from night_report import ROOT,OUT
from runway_views import font
from functools import lru_cache
import numpy as np,csv,math

def traces():
    with (OUT/'preview_summary.csv').open(encoding='utf-8-sig') as f:
        rows=[r for r in csv.DictReader(f) if r['run'].startswith('D5_ring')]
    tracks=[]
    for r in sorted(rows,key=lambda r:(int(r['run'][7:]),float(r['reserve']))):
        series=[]
        for s in sorted((ROOT/r['run']).glob('0*/display_'+r['min_delay_ms']+'.csv')):
            a=np.genfromtxt(s,delimiter=',',names=True)
            t=a['ready']-a['ready'][0]
            assert 8<=t[-1]<8.25
            series.append((t,1000*(a['ready']-a['capture']),np.flatnonzero(np.diff(a['serial'])==0)+1))
        assert len(series)==3
        assert sum(len(q[2]) for q in series)==int(r['held'])
        assert sum(len(q[0])-1 for q in series)==int(r['steps'])
        tracks.append((r,series))
    return tracks

def draw(tracks):
    assert len(tracks) in (2,4)
    top=200
    step=232
    w,h=1616,top+len(tracks)*step+124
    img=Image.new('RGB',(w,h),'#08141e')
    d=ImageDraw.Draw(img)
    white='#f3f8f9';muted='#b0c2ce';cyan='#80e2d2';gold='#ffae77'
    face=lru_cache(None)(font)
    def label(x,y,msg,size=22,c=muted,b=False,anchor='lt'):
        d.text((x,y),msg,fill=c,font=face(size,b),anchor=anchor)
    label(52,34,'MicaPlex    /    Six synchronized 190° equisolid cameras',24,cyan,True)
    label(50,77,'Live preview timing',48,white,True)
    label(53,151,'Capture to display-ready image in milliseconds. Each column shows one eight-second run.',24)
    label(w-52,151,'Orange marks a held frame',24,gold,True,'rt')
    peak=max(max(age) for _,series in tracks for _,age,_ in series)
    scale=math.ceil(peak/50)*50
    for i,(r,series) in enumerate(tracks):
        y=top+step*i
        d.line([(52,y),(w-52,y)],'#395061',2)
        edge=r['run'][7:];hz=r['target_hz']
        mode='Reserve' if float(r['reserve']) else 'Standard'
        label(52,y+24,f'{edge} × {edge}   /   {hz} Hz',27,white,True)
        label(52,y+68,f"{mode}  ·  {r['min_delay_ms']} ms minimum",22)
        label(52,y+107,f"{r['held']} / {r['steps']} steps held  ({float(r['held_pct']):.2f}%)",22,gold,True)
        label(52,y+144,f"{float(r['fresh_hz']):.2f} fresh frames/s",22,cyan,True)
        label(52,y+179,f"{float(r['p95_ready_age_ms']):.1f} ms at p95",22)
        for j,(t,age,held) in enumerate(series):
            left=492+j*365
            def pt(x,v):return round(left+341*x/8.25),round(y+196-136*v/scale)
            label(left,y+19,'Trial '+str(j+1),20,white,True)
            label(left+341,y+19,f'{len(held)} held',20,gold if len(held) else muted,False,'rt')
            for v in (0,scale*.5,scale):
                d.line((pt(0,v),pt(8.25,v)),fill='#304756',width=1)
                if not j:label(left-14,pt(0,v)[1],f'{v:g}',18,muted,False,'rm')
            d.line([pt(x,v) for x,v in zip(t,age)],fill=cyan,width=2)
            for k in held:
                x,z=pt(t[k],age[k])
                d.ellipse((x-4,z-4,x+4,z+4),fill=gold)
    y=top+step*len(tracks)
    d.line([(52,y),(w-52,y)],'#395061',2)
    label(52,y+23,'Reserve keeps a spare exposure when available. Each mode uses a separate live replay at normal speed.',23)
    label(52,y+65,'Timing includes frame transfer, selection and credits. Window presentation and monitor refresh are excluded.',23)
    tmp=OUT/'PreviewTiming.tmp.png'
    img.save(tmp)
    tmp.replace(OUT/'PreviewTiming.png')
    print(len(tracks),'comparisons',w,h,scale)
if __name__=='__main__':draw(traces())
