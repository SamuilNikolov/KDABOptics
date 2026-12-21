"""Matched roof views at the authored scene instant, without spatial resampling."""
from night_report import OUT,ROOT,export,read
from passage_check import Fleet,axes,hull,lens_from_record,np
from PIL import Image,ImageDraw
from runway_views import font
from io import BytesIO
import csv,sys
plans=[('B739','departure','Boeing 737-900ER'),('A320neo','landing','Airbus A320neo'),
       ('DA42','landing','Diamond DA42'),('C172P','departure','Cessna 172P'),('DA62','departure','Diamond DA62')]

def build(high=False,test=False):
    with (OUT/'runway_arc.csv').open(encoding='utf-8-sig') as f:
        times={(r['actor'],r['kind']):float(r['center_s']) for r in csv.DictReader(f)}
    fleet=Fleet()
    cases=[]
    for i,(actor,kind,name) in enumerate(plans[:2] if high else plans):
        a=ROOT/f'A4_{kind}1'/f'{i:02d}_{actor}_{kind}'
        b=ROOT/f'M6_roof_{actor}'/f'00_{actor}_{kind}'
        c=ROOT/f'M7_gate_{actor}'/f'00_{actor}_{kind}'
        dirs=[a,a] if test else [b,c] if high else [a,b]
        if any(read(p.parent/'state.json',{}).get('stage')!='complete' for p in dirs):continue
        cases.append((actor,kind,name,dirs))
    if not cases:return
    W,H=1512,142+len(cases)*316
    bg='#08141e';mint='#8ce4d7';white='#eff5f5'
    sheet=Image.new('RGB',(W,H),bg)
    d=ImageDraw.Draw(sheet)
    title='Sensor resolution' if high else 'Runway detail'
    d.text((24,14),'MicaPlex    /    '+title+'     ·     Native sensor crops',font=font(34,True),fill=white)
    d.text((24,70),'Simulated    /    Same aircraft pose and lens direction in each row    /    No enlargement or sharpening',font=font(23),fill=mint)
    rows=[];credits=set()
    for i,(actor,kind,name,dirs) in enumerate(cases):
        xyz=fleet.at(times[actor,kind])[actor]
        pts=hull(actor)@axes(*xyz[3:])+xyz[:3]
        for j,p in enumerate(dirs):
            meta=read(p/'trial.json')
            credits.add(meta['maps'])
            lens=lens_from_record(dict(edge=meta['edge'],cameras=meta['lenses']),0,True)
            assert meta['actor']==actor and lens.model==1
            uv,ok=lens.project(pts)
            assert ok.all()
            if not j:ref=lens
            assert np.allclose(ref.R,lens.R,atol=1e-5) and np.allclose(ref.eye,lens.eye)
            assert abs(ref.f/ref.w-lens.f/lens.w)<.0001
            w,h=720,242
            x,y=np.clip(np.rint((uv.min(0)+uv.max(0)-[w,h])/2).astype(int),0,[lens.w-w,lens.h-h])
            assert (uv.min(0)>[x,y]).all() and (uv.max(0)<[x+w,y+h]).all()
            raw=Image.open(p/'Camera0.png').convert('RGB')
            assert raw.width==lens.w and raw.height>lens.h
            left=24+744*j;top=126+316*i
            sheet.paste(raw.crop((x,y,x+w,y+h)),(left,top+43))
            role=('1280','1536')[j] if high else ('Earlier','Revised')[j]
            width=np.ptp(uv[:,0]);rate=meta['stats']['delivery_fps']
            d.text((left,top),f'{name}   /   {kind}',font=font(22,True),fill=white)
            d.text((left+w,top),f'{role}   ·   {width:.0f} px   ·   {rate:.1f} fps',font=font(21,True),fill=mint,anchor='ra')
            rows.append(dict(actor=actor,kind=kind,run=p.parent.name,scene_s=times[actor,kind],
                fov=meta['lenses']['cam0']['fov'],sensor_width=lens.w,crop_x=x,crop_y=y,span_px=round(width,2),
                fps=round(rate,2),fog=round(meta['weather']['fog_density'],6),sun_elevation=round(meta['weather']['sun_elevation'],2)))
    f=font(16,True);lines=[]
    for credit in sorted(credits):
        assert 'Google' in credit
        lines.append('')
        for word in credit.split():
            if f.getlength(lines[-1]+' '+word)>W-60:lines.append('')
            lines[-1]+=' '+word
    out=Image.new('RGB',(W,H+len(lines)*27+67),bg)
    out.paste(sheet)
    d=ImageDraw.Draw(out)
    d.text((24,H),'Widths use projected geometry. Rates cover the entire take. Lighting and atmospheric settings can vary across runs.',font=font(21),fill=mint)
    for k,line in enumerate(lines):d.text((20,H+40+27*k),line,font=f,fill=white)
    buf=BytesIO();out.save(buf,format='PNG')
    prefix='GateDetail' if high else 'RoofDetail'
    if test:print('validated',len(cases),'reference views');return
    (OUT/(prefix+'.png')).write_bytes(buf.getvalue())
    export(prefix+'.csv',rows)
    print(prefix,len(cases),'pairs')
if __name__=='__main__':
    build(test='--test' in sys.argv)
    if '--test' not in sys.argv:build(True)
