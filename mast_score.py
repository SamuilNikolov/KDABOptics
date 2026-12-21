"""Check, score and compare the paired mast trials using immutable captured observations."""
from mast_capture import np,read_json,save_json,reference,out,plan,cases,validate,zlib,sys
from profile_score import summarize,image
from field_integrity import clip,Fleet,distances
from physical_summary import paired
from fisheye_gallery import Plate,teal,gold,ink,pale,rail
import csv,re

def analyze(key,custom=None,root=out):
    folder=root/key
    p=plan(key) if custom is None else custom
    data=read_json(folder/'run.json')
    manifest=read_json(folder/'plan.json')
    assert manifest==dict(**p,sha256=data['sha256'])
    assert all(data['sha256'][k]==v for k,v in read_json(reference/'135/plan.json')['sha256'].items())
    assert len(data['windows'])==len(p['windows'])==30
    events=(folder/'run.log').read_text(errors='replace')
    for phrase in ['Optics enhanced scenery parked=42','Optics B739 airline paint active',
            'Optics separate cube plates enabled','Scenic.json done','Optics trial finished by local recorder']:
        assert phrase in events
    direct=p['field']<90
    if direct:assert 'Optics 6 cached direct views available' in events
    a,b=map(int,re.search(r'Optics cube renders background=(\d+) fleet=(\d+)',events).groups())
    assert 4<=a<100 and b>=(4 if direct else 6)*900
    cal=None
    durations=[]
    for j,item in enumerate(p['windows']):
        q=read_json(folder/f'{j:02d}.json')
        old=read_json(reference/f'135/{j:02d}.json')
        assert item==q['plan']
        if not p.get('transfer'):assert item==old['plan']
        if cal is None:
            cal=q['calibration']
            validate(cal,p)
        assert cal==q['calibration']
        rows=q['rows']
        assert len(rows)==30
        if p.get('transfer'):
            np.testing.assert_allclose([r['t'] for r in rows],item['start_s']+np.arange(30)/12,atol=1e-6,rtol=0)
        else:assert [r['t'] for r in rows]==[r['t'] for r in old['rows']]
        for k in ('frame','serial'):assert np.all(np.diff([r[k] for r in rows])==1)
        raw=image(folder/f'{j:02d}.png')[0]
        assert raw.shape==(2048,3072,3) and zlib.crc32(raw)==rows[19]['crc']
        durations.extend(r['inference_ms'] for r in rows[7:])
    s=summarize(key,folder,data,durations)
    fleet=Fleet()
    rows=[clip(folder,j,fleet) for j in range(30)]
    samples=np.array([q['supported'] for q in rows])
    assert samples.tolist()==s['support']
    assert sum(q['nominal'] for q in rows)==len(s['nominal'])
    assert sum(q['east40'] for q in rows)==len(s['supported_shift_only'])
    save_json(folder/'directional.json',dict(name=key,field=p['field'],height_m=p['height_m'],fog_density=p['fog_density'],
        support=int(samples.sum()),angles_deg=s['supported_angle_deg'],nominal=len(s['nominal']),
        unverified=s['stages'].get('unverified',0),sustained=s['qualified'],by_phase=samples.reshape(5,6).sum(0).tolist(),
        by_aircraft=samples.reshape(5,6).sum(1).tolist(),directional=np.array([q['directions'] for q in rows]).sum(0).tolist(),
        clips=rows))

def report():
    base=read_json(reference/'135/directional.json')
    base.update(height_m=1.5,fog_density=.007)
    scores={'135':base}
    for k in cases:
        path=out/k/'directional.json'
        if path.exists():scores[k]=read_json(path)
    changes={k:paired(v,base) for k,v in scores.items()}
    save_json(out/'Comparison.json',dict(magnitudes_m=distances.tolist(),scores=scores,paired_with_135=changes))
    items=sorted(scores.items(),key=lambda r:(-r[1]['field'],-r[1]['fog_density'],r[1]['height_m']))
    with (out/'Comparison.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['trial','field','height_m','fog_density','support','unverified','sustained','nominal',
            'roll','climb','downwind','final','rollout','taxi','C172P','DA42','DA62','A320neo','B739',
            '10m','20m','40m','80m','160m','median_deg','p95_deg'])
        for key,x in items:
            w.writerow([key,x['field'],x['height_m'],x['fog_density'],x['support'],x['unverified'],x['sustained'],
                x['nominal'],*x['by_phase'],*x['by_aircraft'],*x['directional'][1:],*(x['angles_deg'] or ['',''])])
    p=Plate(1630,449+len(items)*80)
    p.head('Can the roof cameras see the runway?', 'Same six sensor positions on a 12 cm ring. Only height, lens layout and simulated haze vary. Each phase has 75 scored moments.')
    columns=[32,212,322,440,726,810,911,1040,1120,1220,1330,1444,1540]
    for x,label in zip(columns,['Field','Height','Haze','Support  /  450','Roll','Climb','Downwind','Final','Rollout','Taxi','Error','Alerts','40 m']):
        p.word(x,153,label,18,pale,True)
    for j,(key,q) in enumerate(items):
        y=215+j*80
        a=q['field']
        if j%2==0:p.d.rectangle((19,y-20,p.im.width-20,y+53),'#162839')
        p.word(32,y,'6 × 135°' if a==135 else f'190° + {a}°',21,ink,True)
        p.word(212,y,f"{q['height_m']:g} m",19,ink)
        p.word(322,y,'Low' if q['fog_density']<.007 else 'Default',18,pale)
        p.bar(440,y+9,192,q['support']/450,teal)
        p.word(652,y,q['support'],21,teal,True)
        for x,n in zip(columns[4:10],q['by_phase']):
            p.word(x,y,n,20,ink)
            p.bar(x,y+27,66,n/75,teal)
        p.word(1330,y,f"{q['angles_deg'][1]:.2f}°" if q['angles_deg'] else '–',18,ink)
        p.word(1444,y,q['nominal'],19,gold if q['nominal'] else pale)
        p.word(1540,y,q['directional'][3],20,gold,True)
        print(key,q['support'],q['by_phase'],q['nominal'],q['directional'][3])
    for j,label in enumerate([
        'Height is simulated above the estimated roof. Haze uses Unreal density 0.007 or 0.0005. These settings do not establish meteorological visibility.',
        'Mixed rigs use four 190° views and two fixed runway views. All views are equidistant at 1024 px. Each narrow lens has a dedicated source render.',
        'Support needs two matched tracks. Error is their p95 angular residual. Alerts counts clips with any nominal alert out of 30.',
        'The 40 m column counts new sustained alerts with matched observations across 30 clips × 12 directions. Replays reuse paths, lights and scenery.']):
        p.word(32,230+80*len(items)+j*47,label,18,pale)
    p.im.save(out/'Comparison.png')
if __name__=='__main__':
    for key in sys.argv[1:]:analyze(key)
    report()
