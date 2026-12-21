"""Combine scored phase captures without recalculating detections or dropping no-lock windows."""
from sitegeo import read_json,save_json,np
from range_score import out
from PIL import Image,ImageDraw,ImageFont
from collections import Counter
methods=dict(standard='Six wide   ·   1024',detail='Six wide   ·   1536',pair='Runway pair   ·   Cube',direct='Runway pair   ·   Direct')
names=['Rotation','Climb','Outbound','Bank','Approach','Taxi']
def collect():
    results={}
    for label in methods:
        src=out/label
        run=read_json(src/'run.json')
        scores=read_json(src/'summary.json')
        site=read_json(src/'obstruction.json')
        plan=read_json(src/'plan.json')
        settings=plan['settings']
        assert run['sha256']==plan['sha256'] and settings['label']==label
        lock={k:run['sha256'][k] for k in ['detect.py','proposals.py','circuits.json','proposal_weights.npz']}
        if label=='standard':
            reference=lock
            events=plan['plan']
        assert reference==lock and plan['plan']==events
        assert len(run['windows'])==len(site)==len(scores['clips'])==30
        assert not settings['electrons']
        phases={p:Counter() for p in names}
        episodes=[]
        for clip,geometry,window in zip(scores['clips'],site,run['windows']):
            assert (clip['subject'],clip['phase'])==(geometry['subject'],geometry['phase'])==(window['subject'],window['phase'])
            c=Counter(clip['counts'])
            assert c['monitor_frames']==15 and c['confirmed']<=c['available']<=15
            phase=clip['phase'].capitalize()
            phases[phase].update(c)
            flag=clip['first_shift_s'] is not None
            phases[phase]['flagged']+=int(flag)
            episodes.append(dict(id=clip['subject'],phase=phase,monitor_frames=c['available'],
                      supported_frames=c['confirmed'],matched=c['paired_small']+c['paired_resolved'],
                      full_views=c['resolved']+c['small'],alert=flag,
                      contrast_pixels=geometry['changed_pixels'],span_px=clip['preview']['size'] if clip['preview'] else None))
        total=scores['totals']
        assert total['monitor_frames']==450 and sum(r['available'] for r in phases.values())==total['available']
        results[label]=dict(edge=settings['edge'],cube=settings['cube'],median_fps=float(np.median([w['hz'] for w in run['windows']])),
                   median_ms=run['latency_ms']['p50'],skips=sum(w['skips'] for w in run['windows']),drops=run['producer']['dropped'],
                   acquired=sum(x['monitor_frames']>0 for x in episodes),confirmed=total['confirmed'],available=total['available'],
                   nominal_alert_frames=total['nominal_alerts'],offset_alert_clips=scores['clips_with_alert'],phases=phases,episodes=episodes)
    return results
def draw(data):
    page=Image.new('RGB',(1500,845),'#101b25')
    pen=ImageDraw.Draw(page)
    def label(x,y,text,size=18,color='#c6d1db',bold=False,anchor='la'):
        font='segoeuib' if bold else 'segoeui'
        pen.text((x,y),text,font=ImageFont.truetype('C:/Windows/Fonts/'+font+'.ttf',size),fill=color,anchor=anchor)
    label(37,27,'KDAB    /    Where two cameras held a track',34,'white',True)
    label(38,84,'Five aircraft, six phases and 15 monitoring frames per clip. Each cell counts usable two-view angle measurements out of 75.',20)
    for col,name in enumerate(names):
        label(410+col*140,150,name,19,'white',True,'mm')
    for x,title in [(1246,'Total'),(1390,'Delay')]:label(x,150,title,19,'white',True,'mm')
    for row,(key,result) in enumerate(data.items()):
        y=178+row*94
        label(38,y+7,methods[key],21,'white',True)
        label(38,y+44,f"{result['edge']} px     /     {result['median_fps']:.1f} Hz",17)
        for col,v in enumerate(result['phases'].values()):
            x=344+col*140
            n=v['available']
            color=tuple(int(c) for c in (np.array([35,51,64])+np.array([-18,99,74])*n/75))
            pen.rectangle([x,y,x+132,y+85],fill=color)
            label(x+66,y+41,str(n),27,'white' if n else '#94a6b8',True,'mm')
        label(1246,y+41,f"{result['available']}/450",22,'white',True,'mm')
        label(1390,y+41,f"{result['median_ms']:.0f} ms",20,'#cee1ea',False,'mm')
    label(38,582,'How to read this comparison',23,'#84dacc',True)
    lines=[
        'Each trial uses the same scheduled events and frozen classifier. Frame times vary with rendering speed.',
        'Delay is the median from capture to detection. The two runway layouts have four wide views and two 46° views.',
        'Cube uses the shared rendering. Direct renders the runway lenses separately at their own angular resolution.',
        'A zero can mean obstruction, weak contrast or insufficient tracking evidence. It cannot establish report integrity.'
    ]
    for i,s in enumerate(lines):label(38,635+38*i,s,20)
    page.save(out/'Coverage.png')
if __name__=='__main__':
    data=collect()
    save_json(out/'comparison.json',data)
    draw(data)
    for label,v in data.items():
        print(label,v['available'],v['confirmed'],v['offset_alert_clips'],v['nominal_alert_frames'],v['skips'],v['drops'])
