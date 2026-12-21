"""Predeclared observations and report consistency tests. No training or neural inference."""
from cadence_run import out
from range_score import score_clip
from sitegeo import np,read_json,save_json
from study_images import image,lens_image
from flight import Fleet
from verify_stream import pct
from collections import Counter
from PIL import Image,ImageDraw,ImageFont
import zlib,sys

def compare(idx,fleet):
    window=read_json(out/f'{idx:02d}.json')
    data=window['rows']
    assert len(window['history'])==14 and len(data)==30
    frame,_=image(out/f'{idx:02d}.png')
    assert zlib.crc32(frame)==data[19]['crc32']
    stamps=window['history']+data
    assert all(t['serial']+1+s['skip']==s['serial'] and t['t']<s['t'] for t,s in zip(stamps,stamps[1:]))
    result=dict(plan=window['plan'])
    records={}
    for key in ('one','three'):
        rows=[dict(frame=row['frame'],t=row['t'],objects=row[key]['objects']) for row in data]
        clip=dict(plan=window['plan'],calibration=window['calibration'],rows=rows)
        summary,details=score_clip(clip,fleet)
        n=summary['counts']
        assert n['monitor_frames']==15 and n['total']==23
        summary['cost_ms']=pct([r[key]['cost_ms'] for r in data[7:]])
        summary['suppressed']=sum(len(r[key]['withheld']) for r in data)
        summary['min_views']=min(r['views'] for r in details['nominal'])
        summary['unconfirmed']=n['available']-n['confirmed']
        result[key]=summary
        records[key]=details
    for field in ('preview','median_range_m','elevations_deg'):
        assert result['one'][field]==result['three'][field]
    assert all(p['t']==q['t'] for p,q in zip(records['one']['nominal'],records['three']['nominal'],strict=True))
    save_json(out/f'{idx:02d}.score.json',records)
    return result

def render(values):
    panel=Image.new('RGB',(1592,1084),'#101b25')
    draw=ImageDraw.Draw(panel)
    def label(x,y,s,n=17,color='#c6d6e1',bold=False):
        font='segoeuib' if bold else 'segoeui'
        draw.text((x,y),s,font=ImageFont.truetype('C:/Windows/Fonts/'+font+'.ttf',n),fill=color)
    label(20,17,'Aircraft motion    /    Comparing two image histories',31,'white',True)
    label(20,68,'Identical camera frames and classifier. Counts show geometrically supported two-view measurements out of 15 after association.',19)
    label(20,104,'Short uses adjacent images. Long spaces the past inputs three frames apart, while still scoring every frame.',18)
    for i,item in enumerate(values):
        u,v=i%6,i//6
        x,y=142+239*u,194+175*v
        if u==0:label(20,y+42,item['plan']['subject'],21,'#84dacc',True)
        if v==0:label(x,151,item['plan']['phase'].replace('_',' ').capitalize(),18,'white',True)
        box=item['one']['preview']
        if box:
            bgr,_=image(out/f'{i:02d}.png')
            a,b=np.rint(box['center']).astype(int)
            img=Image.fromarray(lens_image(bgr,box['camera'])[...,::-1])
            crop=img.crop((a-28,b-15,a+28,b+15)).resize((224,120),Image.Resampling.NEAREST)
            panel.paste(crop,(x,y))
        for k,mode in enumerate(('one','three')):
            n=item[mode]['counts']['confirmed']
            color='#84dacc' if n else '#e5b885'
            label(x+k*116,y+126,('Short  ' if k==0 else 'Long  ')+str(n),17,color,True)
    panel.save(out/'Pairing.png')

def score():
    manifest=read_json(out/'plan.json')
    run=read_json(out/'run.json')
    assert run['sha256']==manifest['sha256'] and len(run['windows'])==30
    fleet=Fleet()
    values=[]
    for i,w in enumerate(run['windows']):
        r=compare(i,fleet)
        assert r['plan']==manifest['plan'][i]
        values.append(r)
    aggregate={}
    for mode in ['one','three']:
        total=Counter()
        for row in values:
            obs=row[mode]
            total.update(obs['counts'])
            total.update(suppressed=obs['suppressed'],unconfirmed=obs['unconfirmed'],clips_with_alert=int(obs['first_shift_s'] is not None))
        total['skips']=sum(r['skipped'] for r in run['windows'])
        total['median_window_cost_ms']=float(np.median([r[mode]['cost_ms']['p50'] for r in values]))
        aggregate[mode]=dict(total)
        print(mode,aggregate[mode])
    delta=np.array([x['three']['counts']['confirmed']-x['one']['counts']['confirmed'] for x in values])
    summary=dict(aggregate=aggregate,better=int((delta>0).sum()),worse=int((delta<0).sum()),equal=int((delta==0).sum()),
                 median_hz=float(np.median([x['hz'] for x in run['windows']])),clips=values)
    save_json(out/'summary.json',summary)
    render(values)
    print({k:v for k,v in summary.items() if k not in ['aggregate','clips']})
if __name__=='__main__':score()
