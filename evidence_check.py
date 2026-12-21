"""Check the matched replay archives from disk. No detector tuning or Unreal execution."""
from sitegeo import ROOT,read_json,save_json,np
from pathlib import Path
from collections import Counter
import csv,hashlib,sys,re
from PIL import Image
from airport_trial import transfer
from profile_run import windows

base=ROOT/'Results'
def check(path,plan,reference):
    folder=base/path
    setup=read_json(folder/'plan.json')
    run=read_json(folder/'run.json')
    assert setup['windows']==plan and len(run['windows'])==30
    assert run['sha256']==setup['sha256']
    assert all(setup['sha256'][k]==v for k,v in reference.items())
    s=read_json(folder/'metrics.json')
    d=read_json(folder/'directional.json')
    p=run['producer']
    assert p['published']+p['pending']+p['dropped']==p['requested']
    h=hashlib.sha256()
    supported=0
    unmatched=0
    overload=0
    alarms=0
    for i,w in enumerate(plan):
        file=folder/f'{i:02d}.json'
        score_file=folder/f'{i:02d}.score.json'
        h.update(file.read_bytes())
        h.update(score_file.read_bytes())
        raw=read_json(file)
        m=read_json(score_file)
        assert raw['plan']==w
        cal=raw['calibration']
        assert (cal['edge'],cal['step_hz'])==(1024,12) and len(cal['cameras'])==6
        assert len(raw['rows'])==30 and len(m['matching'])==23 and len(m['nominal'])==15
        for key in ('serial','frame'):assert np.all(np.diff([r[key] for r in raw['rows']])==1)
        ts=np.array([r['t'] for r in raw['rows']])
        assert np.max(abs(ts-w['start_s']-np.arange(30)/12))<1e-6
        assert 'crc' in raw['rows'][19] and (folder/f'{i:02d}.png').is_file()
        pairs=0
        assert d['clips'][i]['subject']==w['subject'] and d['clips'][i]['phase']==w['phase']
        for r in raw['rows']:
            assert not set(r)&{'aircraft','reports','poses','truth'}
            overload+=len(set(r['withheld']))
        for a,b in zip(m['nominal'],m['shifted'],strict=True):
            assert a['t']==b['t']==raw['rows'][a['n']]['t']
            assert a['id']==b['id']==w['subject']
            assert a['state']==b['state']
            def hits(x):return [(v['camera'],v['track'],v['observed_px']) for v in x['per_lens']]
            assert hits(a)==hits(b)
            if a['state']=='measured':
                good=set(map(tuple,m['matching'][a['n']-7]['pairs']))
                n=len({j for j,k,uv in hits(a) if (j,k) in good})
                if n>=2:pairs+=1
                else:unmatched+=1
        assert pairs==s['support'][i]==d['clips'][i]['supported']
        assert m['nominal'][:3]==m['shifted'][:3]
        alarms+=int(any(a['active'] for a in m['nominal']))
        supported+=pairs
    assert sum(s['stages'].values())==450
    assert s['total']==supported and len(s['nominal'])==alarms and s['stages'].get('unverified',0)==unmatched
    assert d['directional']==np.sum([v['directions'] for v in d['clips']],axis=0).tolist()
    return dict(support=supported,nominal=alarms,unverified=unmatched,withheld_lens_frames=overload,
        scored=450,frames=900,sensor_images=5400,retries=s['retries'],observations_and_scores_sha256=h.hexdigest())

def check_package(docs):
    # An interim package still has to include every available scored layout.
    # The strict --final count check remains separate.
    expected=set(k.split('/')[1] for k in docs if k.startswith('Airport/transfer_'))
    with (base/'Airport/Layouts.csv').open(newline='') as file:
        table=list(csv.DictReader(file))
    assert len(table)==10+len(expected)
    assert {'transfer_'+q['preset'] for q in table if q['group']=='other'}==expected
    for row in table:
        if row['group']=='other':
            trial=docs['Airport/transfer_'+row['preset']]
            assert trial['support']==int(row['supported'])
    noisy=set(k.split('/')[1] for k in docs if k.startswith('Adaptive/'))
    with (base/'Adaptive/Comparison.csv').open(newline='') as file:
        costs=list(csv.DictReader(file))
    assert len(costs)==2*len(noisy)
    for mode,folder in [('adaptive','Adaptive'),('baseline','Physical')]:
        selected=[r for r in costs if r['method']==mode]
        assert {r['trial'] for r in selected}==noisy
        for row in selected:
            assert docs[folder+'/'+row['trial']]['support']==int(row['support'])
    import zipfile
    with zipfile.ZipFile(ROOT/'KDAB_Review.zip') as z:
        for src in ('REVIEW.md','Adaptive/Comparison.csv','Airport/Layouts.csv','Airport/Sky.csv','Physical/Trials.csv'):
            assert z.read(src)==(base/src).read_bytes()
    print(len(expected),'alternate layouts,',len(noisy),'noise pairs checked against package')

def run(complete):
    reference=read_json(base/'Physical/135/plan.json')['sha256']
    primary=windows()
    secondary=transfer()
    docs={}
    for folder in ('Physical','Mast','Airport','Adaptive'):
        items=sorted(p.parent.name for p in (base/folder).glob('*/directional.json'))
        for n in items:
            path=folder+'/'+n
            try:docs[path]=check(path,secondary if n.startswith('transfer_') else primary,reference)
            except Exception:
                print('Mismatch',path,flush=True)
                raise
        print(folder,len(items),'trials verified',flush=True)
    groups=Counter(k.split('/')[0] for k in docs)
    assert groups['Physical']==26 and groups['Mast']==7
    if complete:
        assert groups['Airport']==9 and groups['Adaptive']==6
    if complete or '--package' in sys.argv:
        check_package(docs)
        for file in (ROOT/'START_HERE.md',ROOT/'README.md',base/'REVIEW.md'):
            broken=[]
            for link in re.findall(r'\]\(([^)#]+)',file.read_text(encoding='utf-8')):
                if link.startswith(('http://','https://')):continue
                if not (file.parent/link).exists():broken.append(link)
            if broken:raise ValueError((file.name,broken))
    data=dict(complete=complete,groups=dict(groups),trials=docs,
        frames=sum(s['frames'] for s in docs.values()),scored=sum(s['scored'] for s in docs.values()))
    save_json(base/('Evidence.json' if complete else 'EvidenceProgress.json'),data)
    print(len(docs),'archives,',data['frames'],'six-view samples,',data['scored'],'scored moments')
if __name__=='__main__':run('--final' in sys.argv)
