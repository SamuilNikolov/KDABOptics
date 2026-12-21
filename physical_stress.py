"""Separate sampling, lens response and shot-noise checks on the matched 12 cm rig."""
from physical_summary import out,paired,read_json,save_json,Plate,ink,teal,gold,pale,np,csv
from fisheye_gallery import crop,Image,Fleet
import hashlib

resolution=['source768','source1024','source1280','135']
levels=[65000,8000,1150]
def optics(field):
    return ['clean'+str(field),str(field),*(f'noise{x}_{field}' for x in levels)]

def measure(key,base,old):
    path=out/key
    q=read_json(path/'directional.json')
    assert q['field']==base['field'] and q['pitch']==base['pitch']==25
    total=read_json(path/'summary.json')['totals']
    log=read_json(path/'verification.json')
    plan=read_json(path/'plan.json')
    assert plan['sha256']==read_json(out/'135/plan.json')['sha256']
    assert sum(log['withheld'])>=0 and log['count']==900
    h=hashlib.sha256()
    empty=0
    for j in range(30):
        saved=read_json(path/f'{j:02d}.json')
        anchor=old[j]
        assert saved['plan']==anchor['plan']
        for x,y in zip(saved['rows'],anchor['rows'],strict=True):
            assert x['t']==y['t']
            if q['electrons']:
                h.update(np.array(x['noise_keys'],dtype='<u4').tobytes())
            else:assert 'noise_keys' not in x
            if x['withheld']:empty+=1
        a=saved['calibration']
        b=anchor['calibration']
        for k in ('weather','grid','edge','shutter_ms','step_hz','layered'):assert a[k]==b[k]
        for cam,c in a['cameras'].items():
            d=b['cameras'][cam]
            for k in ('enu','forward','up','right','fov','k','cx','cy','direct','ev'):assert c[k]==d[k]
    n=total['observations']
    return dict(key=key,field=q['field'],cube=q['source'],electrons=q['electrons'],loss=q['loss'],
        noise_index_sha256=h.hexdigest() if q['electrons'] else None,observations=n,without_match=n-total.get('near_hull',0),
        persistent_without_match=total['persistent']-total.get('persistent_near',0),overload_frames=empty,
        support=q['support'],sustained=q['sustained'],unverified=q['unverified'],nominal=q['nominal'],
        alerted_40m=q['directional'][3],median_p95_deg=q['angles_deg'],contrast=paired(q,base),
        stepped_analysis_p95_ms=read_json(path/'run.json')['latency_ms']['p95'])

def label(q):
    if q['loss']=='clear':return 'Ideal optics'
    return f"{q['electrons']:,} e⁻" if q['electrons'] else 'Lens only'

def report():
    results={}
    for field in (135,190):
        base=read_json(out/str(field)/'directional.json')
        old=[read_json(out/str(field)/f'{j:02d}.json') for j in range(30)]
        for k in dict.fromkeys((resolution if field==135 else [])+optics(field)):
            if not (out/k/'directional.json').exists():continue
            results[k]=measure(k,base,old)
    assert len({x['noise_index_sha256'] for x in results.values() if x['electrons']})<=1
    save_json(out/'Stress.json',results)
    with (out/'Stress.csv').open('w',newline='') as stream:
        keys=[k for k in results['135'] if k not in ('noise_index_sha256','contrast','median_p95_deg')]
        w=csv.writer(stream)
        w.writerow([*keys,'median_deg','p95_deg','delta_supported','clips_gained','clips_tied','clips_lost'])
        for key,q in results.items():
            data=q['contrast']
            w.writerow([*(q[k] for k in keys),*(q['median_p95_deg'] or ['','']),data['support_difference'],data['clips_gained'],data['clips_tied'],data['clips_lost']])
            print(key,q['support'],q['nominal'],q['unverified'],q['without_match'],q['overload_frames'])
    p=Plate(1620,1370)
    p.head('Sampling precision and optical noise','Six separate 1024 px sensors at +25°. Repeated the same 30 simulated clips. Each row is a separate Unreal render and tracking pass.')
    cols=[32,256,534,667,822,974,1136,1280,1455]
    def group(y,title,keys,source=False):
        p.word(32,y,title,23,teal,True)
        for x,h in zip(cols,['Cube face' if source else 'Response','Support  /  450','Clips','Unverified','Nominal','40 m','Unmatched','Overload','Error']):
            p.word(x,y+48,h,18,pale,True)
        for i,k in enumerate(keys):
            t=y+92+i*52
            if k not in results:continue
            q=results[k]
            if k in ('135','190'):p.d.rectangle((21,t-11,1597,t+36),'#1a3749')
            p.word(32,t,f"{q['cube']} px" if source else label(q),20,ink,True)
            p.bar(256,t+9,174,q['support']/450,teal)
            p.word(447,t,q['support'],20,teal,True)
            for x,name in zip(cols[2:8],['sustained','unverified','nominal','alerted_40m','without_match','overload_frames']):
                p.word(x,t,f'{q[name]:,}',19,gold if name in ('unverified','nominal','overload_frames') and q[name] else ink)
            p.word(cols[8],t,f"{q['median_p95_deg'][1]:.2f}°" if q['median_p95_deg'] else '–',19,ink)
    group(135,'135° field    /    changing source resolution',resolution,True)
    group(453,'135° field    /    changing optics, 1536 px sources',optics(135))
    group(822,'190° field    /    changing optics, 1536 px sources',optics(190))
    for j,text in enumerate([
        'Clips require support in 12 of 15 moments. Unverified counts measurements without two matched tracks. Error is p95 on supported moments.',
        'Nominal counts clips with an alert. The 40 m test counts newly detected directional offsets out of 360. Unmatched counts proposals beyond the match gates.',
        'Overload counts frames with withheld candidates out of 690 after warmup. Ideal omits added optical losses. Lens only includes blur, falloff and color fringing.',
        'Noise rows add Gaussian shot and 3 e⁻ read noise, indexed identically across trials. The scale is electrons per unit linear signal, independent of exposure.']):
        p.word(32,1182+43*j,text,17,pale)
    p.im.save(out/'Stress.png')
    return results

def pictures(data):
    fleet=Fleet()
    p=Plate(1620,1260)
    p.head('The same aircraft under five sensor settings','The boxes below use the archived sensor images, centered from the known trajectory for inspection after tracking. No sharpening or denoising.')
    for i,key in enumerate(optics(135)):
        x=32+315*i
        p.word(x,141,label(data[key]),21,teal,True)
    for j,(clip,cam,f) in enumerate([(19,0,135),(25,1,135),(1,0,135),(19,0,190),(25,1,190),(1,0,190)]):
        y=189+169*j
        d=read_json(out/str(f)/f'{clip:02d}.json')
        p.word(32,y,f"{d['plan']['subject']}   /   {d['plan']['phase']}      ·      {f}°    /    camera {cam}      ·      {d['rows'][19]['t']:.3f} s",18,ink)
        for i,key in enumerate(optics(f)):
            raw,patch,target=crop(fleet,out/key,clip,cam)
            if patch is None:raise ValueError((key,clip,cam))
            p.photo(patch.crop((0,3,68,33)),32+315*i,y+32,272,120,True)
    p.word(32,1210,'4× nearest pixels. The same cube resolution and replay times apply across each row. Narrower fields provide more pixels per degree at the optical axis.',18)
    p.im.save(out/'NoiseCrops.png')
if __name__=='__main__':
    data=report()
    if all(k in data for field in (135,190) for k in optics(field)):pictures(data)
