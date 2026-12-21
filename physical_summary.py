"""Compare retained optical observations by field, tilt, source resolution and noise."""
from cache_trial import experiments,design,out,read_json,save_json,np,source
from field_integrity import clip,Fleet,distances
from fisheye_gallery import Plate,teal,gold,ink,pale,rail
from fisheye_layout import limits
import sys,csv
def measure(key,fleet):
    path=out/key
    config=read_json(path/'plan.json')
    assert config==dict(**design(key),sha256=read_json(out/'135/plan.json')['sha256'])
    data=read_json(path/'metrics.json')
    rows=[clip(path,j,fleet) for j in range(30)]
    samples=np.array([q['supported'] for q in rows])
    assert samples.tolist()==data['support']
    assert sum(q['nominal'] for q in rows)==len(data['nominal'])
    assert sum(q['east40'] for q in rows)==len(data['supported_shift_only'])
    counts=np.array([r['directions'] for r in rows])
    by_id=samples.reshape((5,6)).sum(axis=1).tolist()
    phases=samples.reshape((5,6)).sum(axis=0).tolist()
    f,p,c,e,opt=experiments[key]
    assert len(set(config['fields']))==1
    margin=f/2-max(limits(p,-4))
    diff=np.array(read_json(path/'verification.json')['absolute_channel_change'])
    comparisons={}
    if len(diff):
        checks=read_json(path/'verification.json')['exact_detection_lists']
        prior=read_json(source/('offset' if key=='135' else 'offset190')/'metrics.json')
        comparisons=dict(mean_channel_error=float(diff[:,0].mean()),max_channel_error=int(diff[:,1].max()),
                proportion_over_3=float(diff[:,2].mean()),identical_lists=sum(checks),reference=prior['total'])
    summary=dict(name=key,field=f,pitch=p,source=c,electrons=e,loss=opt,margin_deg=margin,
        support=int(samples.sum()),sustained=data['qualified'],nominal=len(data['nominal']),
        unverified=data['stages'].get('unverified',0),eligible=sum(q['available'] for q in rows),
        directional=counts.sum(axis=0).tolist(),angles_deg=data['supported_angle_deg'],
        by_aircraft=by_id,by_phase=phases,clips=rows,compared_to_uncached=comparisons)
    save_json(path/'directional.json',summary)
    return summary

def paired(a,b):
    # Keep the repeated measurements from each event together. Holding
    # out an aircraft also removes its six events and all related moments.
    diff=np.array([q['supported'] for q in a['clips']])-np.array([q['supported'] for q in b['clips']])
    by_aircraft=diff.reshape(5,6).sum(axis=1)
    by_phase=diff.reshape(5,6).sum(axis=0)
    return dict(support_difference=int(diff.sum()),clips_gained=int((diff>0).sum()),
        clips_tied=int((diff==0).sum()),clips_lost=int((diff<0).sum()),changes=diff.tolist(),
        omit_each_aircraft=(diff.sum()-by_aircraft).tolist(),omit_each_phase=(diff.sum()-by_phase).tolist())

def report(scores):
    root=out
    pairs={key:paired(q,scores['135']) for key,q in scores.items()}
    save_json(root/'Results.json',dict(magnitudes_m=distances.tolist(),scores=scores,paired_with_135=pairs))
    with (root/'Trials.csv').open('w',newline='') as stream:
        w=csv.writer(stream)
        w.writerow(['run','full_fov','elevation','cube_width','electrons','loss','support_of_450',
            'sustained_of_30','unverified','nominal_clips','eligible','10m','20m','40m','80m','160m',
            'median_deg','p95_deg','C172P','DA42','DA62','A320neo','B739','roll','climb','downwind','final','rollout','taxi'])
        for key,q in scores.items():
            w.writerow([key,*experiments[key],q['support'],q['sustained'],q['unverified'],q['nominal'],q['eligible'],
                       *q['directional'][1:],*(q['angles_deg'] or ['','']),*q['by_aircraft'],*q['by_phase']])
    names=sorted((q for q in scores if q.isdecimal()),key=int)
    if len(names)<2:return
    b=Plate(1680,604+len(names)*76)
    b.head('How wide should the fisheyes be?','Fixed +25° tilt, six 1024 px eyes, 12 cm mounting radius and moderate optical losses. Replayed the same 30 clips at each full field angle.')
    b.word(32,147,'Support requires two measured tracks matched to the subject. The six phases each have 75 scored moments.',21,ink)
    b.word(32,191,'Margin is the geometric allowance for two views from −4° through zenith before obstructions. A negative value leaves gaps.',18)
    columns=[32,158,303,602,715,835,970,1100,1230,1330,1450,1565]
    for x,label in zip(columns,['Field','Margin','Support  /  450','Roll','Climb','Downwind','Final','Rollout','Taxi','Error','Nominal','40 m']):
        b.word(x,260,label,19,pale,True)
    for i,key in enumerate(names):
        y=328+i*76
        q=scores[key]
        if key=='135':b.d.rectangle((18,y-24,1660,y+52),'#1a3749')
        margin=q['margin_deg']
        b.word(32,y,f"{key}°",22,ink,True)
        b.word(158,y,f"{margin:+.3f}°" if abs(margin)<.05 else f"{margin:+.1f}°",20,gold if margin<0 else pale)
        b.bar(303,y+10,198,q['support']/450,teal)
        b.word(520,y,q['support'],21,teal,True)
        for x,n in zip(columns[3:9],q['by_phase']):
            b.word(x,y,n,19,ink)
            b.bar(x,y+27,75,n/75,teal if n else rail)
        b.word(1330,y,f"{q['angles_deg'][1]:.2f}°" if q['angles_deg'] else '–',19,ink)
        b.word(1450,y,q['nominal'],20,ink)
        b.word(1565,y,q['directional'][3],21,gold,True)
    y=352+76*len(names)
    for j,s in enumerate([
        'Error is the 95th percentile over supported measurements. Nominal counts clips that produced an alert without an added report shift.',
        'The final column counts sustained, supported shifts unique to a changed report. There are 30 clips × 12 directions, with 40 m horizontal displacement.',
        'The 1536 px background cubes stay fixed between updates. Aircraft are rendered per eye. Sampling uses four rays per pixel with no added shot noise.',
        'These simulated clips reuse aircraft, backgrounds and flight paths. More correlated samples do not establish a deployment success rate.']):
        b.word(32,y+51*j,s,18,pale)
    b.im.save(root/'Fields.png')

def run():
    fleet=Fleet()
    scores={}
    for key in experiments:
        path=out/key
        if not (path/'metrics.json').exists():continue
        cache=path/'directional.json'
        if key in sys.argv or not cache.exists() or cache.stat().st_mtime<(path/'metrics.json').stat().st_mtime:
            q=measure(key,fleet)
        else:q=read_json(cache)
        scores[key]=q
        print(key,q['support'],q['nominal'],q['directional'][3],q['by_phase'])
    if '135' in scores:report(scores)
if __name__=='__main__':run()
