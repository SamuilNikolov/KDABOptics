"""Validate time, physical mount and source bindings before scoring image evidence."""
from mount_run import out,design,cases,validate,read_json,save_json
from profile_score import summarize,image
from response_run import root as previous
from fisheye_gallery import Plate,teal,ink,pale,gold
import zlib,sys,numpy as np

def review(name):
    root=out/name
    config=design(name)
    manifest=read_json(root/'plan.json')
    run=read_json(root/'run.json')
    assert manifest==dict(**config,sha256=run['sha256'])
    assert run['sha256']==read_json(out/'site/plan.json')['sha256']
    assert len(run['windows'])==30
    log=(root/'run.log').read_text(errors='replace')
    assert 'Optics enhanced scenery parked='+('42' if config['parked'] else '0') in log
    assert 'Optics B739 airline paint active' in log and 'Scenic.json done' in log
    assert 'Optics retaining static airframe' not in log and 'Optics B739 finish missing' not in log
    reference=previous/(('wide' if config['fields'][0]==190 else 'tilted')+
                        ('_mild' if any(config['response']) else '_clear'))
    cal=None
    durations=[]
    stats={'lists_identical':0,'photos_identical':0,'withheld':0}
    for j,w in enumerate(config['windows']):
        item=read_json(root/f'{j:02d}.json')
        base=read_json(reference/f'{j:02d}.json')
        assert item['plan']==w==base['plan']
        rows=item['rows']
        assert len(rows)==30
        assert [r['t'] for r in rows]==[r['t'] for r in base['rows']]
        assert np.max(np.abs([r['t'] for r in rows]-(w['start_s']+np.arange(30)/12)))<1e-6
        for k in ('serial','frame'):
            assert np.all(np.diff([r[k] for r in rows])==1)
        if cal is None:
            cal=item['calibration']
            validate(cal,config)
            eyes=np.array([cam['enu'] for cam in cal['cameras'].values()])
            gap=np.linalg.norm(eyes-np.roll(eyes,1,axis=0),axis=1)
            across=np.linalg.norm(eyes-np.roll(eyes,3,axis=0),axis=1)
            np.testing.assert_allclose(gap,config['radius'],atol=.00001)
            np.testing.assert_allclose(across,config['radius']*2,atol=.00001)
            stats.update(adjacent_m=gap.tolist(),opposite_m=across.tolist(),center=eyes.mean(0).tolist())
        assert item['calibration']==cal
        durations.extend(r['inference_ms'] for r in rows[7:])
        picture=image(root/f'{j:02d}.png')[0]
        assert picture.shape==(2048,3072,3) and zlib.crc32(picture)==rows[19]['crc']
        stats['photos_identical']+=int(rows[19]['crc']==base['rows'][19]['crc'])
        stats['lists_identical']+=sum(a['objects']==b['objects'] for a,b in zip(rows,base['rows'],strict=True))
        stats['withheld']+=sum(len(r['withheld']) for r in rows)
    save_json(root/'geometry.json',stats)
    return summarize(name,root,run,durations)

def overview():
    labels={'site':'Common center','bare':'No parked models','base':'Common center','broad':'Common center',
           'offset':'Six cubes','offset190':'Six cubes','planar':'Six planes','larger':'Six planes',
           'cached':'Six cached planes','cached_clear':'Six cached planes'}
    modes=['bare','site','cached_clear','base','broad','offset','offset190','planar','larger','cached']
    scores={k:read_json(out/k/'metrics.json') for k in modes if (out/k/'metrics.json').exists()}
    if not scores:return
    p=Plate(1630,1180)
    p.head('Separated cameras at the MicaPlex','Each row uses the detailed site, the same 30 flight clips and six 1024 px sensors. All cameras aim 25° up at 135°, or 12° up at 190°.')
    xs=[32,310,447,586,735,923,1140,1290,1390]
    names=['Source','Field','Radius','Source px','Losses','Supported','Error p95','Shift','Base']
    for x,s in zip(xs,names):p.word(x,145,s,19,ink,True)
    for j,name in enumerate(modes):
        q=scores.get(name)
        if not q:continue
        f,pitch,r,path,n,resp,parked=cases[name]
        yy=205+j*74
        if j%2==0:p.d.rectangle((20,yy-16,1608,yy+47),'#172e42')
        entries=[labels[name],f'{f}°',f'{round(100*r)} cm',n,'Moderate' if any(resp) else 'None',
              f"{q['total']} / 450",f"{q['supported_angle_deg'][1]:.2f}°",len(q['supported_shift_only']),len(q['nominal'])]
        for m,(x,s) in enumerate(zip(xs,entries)):
            p.word(x,yy,s,20,teal if m==5 else gold if m==7 else ink,m in (0,5))
        p.bar(1455,yy+11,128,q['total']/450,teal)
    for j,txt in enumerate([
        'Support counts moments with measured bearings and two correctly associated tracks. Only those moments contribute to the angular error.',
        'Shift counts clips with supported alerts unique to the altered report. Base counts clips with nominal alerts. All parked models are static.',
        'A 12 cm radius gives 24 cm across opposite eyes. Plane sources lose angular sampling density at the optical center.',
        'Deterministic 12 Hz scene time. These clips do not measure throughput or provide an operational success rate.']):
        p.word(32,968+j*45,txt,19,pale)
    p.im.save(out/('Comparison.png' if len(scores)==len(cases) else 'Partial.png'))
    save_json(out/'scores.json',scores)
if __name__=='__main__':
    for k in cases:
        if (out/k/'run.json').exists() and (k in sys.argv or not (out/k/'metrics.json').exists()):
            review(k)
    overview()
