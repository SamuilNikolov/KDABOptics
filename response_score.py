"""Evaluate each response profile on the fixed second set of event times."""
from response_run import root,out,layouts,cases,design,jobs,read_json,save_json,np
from profile_score import summarize
from profile_run import out as prior,validate
from study_images import image
from fisheye_gallery import Plate,ink,pale,teal,gold
import sys,copy,zlib

def inspect(name):
    folder=root/name
    mode,level=name.split('_')
    plan=read_json(folder/'plan.json')
    run=read_json(folder/'run.json')
    assert plan==dict(**design(name),sha256=run['sha256'])
    assert plan['sha256']==read_json(root/jobs[0]/'plan.json')['sha256']
    assert len(run['windows'])==30
    durations=[];camera=None;compared=0;lists=0;photos=0
    for j,target in enumerate(plan['windows']):
        q=read_json(folder/f'{j:02d}.json')
        assert target==q['plan']
        rows=q['rows']
        assert len(rows)==30
        expected=target['start_s']+np.arange(30)/12
        assert np.max(abs(expected-[r['t'] for r in rows]))<1.e-6
        for k in ('serial','frame'):
            assert np.all(np.diff([r[k] for r in rows])==1)
        durations.extend(r['inference_ms'] for r in rows[7:])
        if camera is None:
            camera=q['calibration']
            validate(camera,plan)
        assert q['calibration']==camera
        photo=image(folder/f'{j:02d}.png')[0]
        assert photo.shape==(2048,3072,3) and rows[19]['crc']==zlib.crc32(photo)
        if level=='clear' and mode=='level135':continue
        src=prior/mode if level=='clear' else root/(mode+'_clear')
        original=read_json(src/f'{j:02d}.json')
        assert target==original['plan']
        assert [r['t'] for r in original['rows']]==[r['t'] for r in rows]
        def fixed(metadata):
            c=copy.deepcopy(metadata)
            for cam in c['cameras'].values():
                for f in ('sigma_center_px','sigma_rim_px','falloff_ev','fringe_px'):cam.pop(f,None)
            return c
        assert fixed(camera)==fixed(original['calibration'])
        compared+=1
        photos+=int(np.array_equal(photo,image(src/f'{j:02d}.png')[0]))
        lists+=sum(r['objects']==b['objects'] for r,b in zip(rows,original['rows'],strict=True))
    compare=dict(compared=compared,equal_lists=lists,equal_images=photos)
    save_json(folder/'differences.json',compare)
    print(compare)
    if level!='clear':assert not photos
    return summarize(name,folder,run,durations)

labels={'tilted':'135°   +25°  ED','level135':'135°   +12°  ED','equisolid':'160°   +12°  ES',
        'equidistant':'160°   +12°  ED','wide':'190°   +12°  ED'}
def table():
    data={k:read_json(root/k/'metrics.json') for k in jobs if (root/k/'metrics.json').exists()}
    if not data:return
    p=Plate(1610,1090)
    p.head('How lens response affects aircraft tracking','Five layouts on the same 30 clips from the second flight schedule. Six 1024 px views, 12 Hz, synthetic daylight. Motion support enabled.')
    titles=['No added losses','Moderate losses','Strong losses']
    p.word(31,155,'Ring geometry',23,ink,True)
    for col,title in enumerate(titles):
        x=285+443*col
        p.word(x,155,title,22,ink,True)
        p.word(x,192,'Supported      Shift   Base     Error p95',18,pale)
    for i,k in enumerate(['level135','tilted','equidistant','equisolid','wide']):
        y=254+110*i
        if i%2==0:p.d.rectangle((18,y-21,1592,y+72),'#172e42')
        p.word(31,y,labels[k],21,ink,True)
        for col,level in enumerate(cases):
            x=285+443*col
            r=data.get(k+'_'+level)
            if not r:continue
            p.word(x,y,f"{r['total']} / 450",22,teal,True)
            p.word(x+143,y,len(r['supported_shift_only']),22,gold,True)
            p.word(x+209,y,len(r['nominal']),22,ink,True)
            if r['supported_angle_deg']:p.word(x+281,y,f"{r['supported_angle_deg'][1]:.2f}°",22,ink)
            p.bar(x,y+42,377,r['total']/450,teal)
    for i,line in enumerate([
      'Supported requires a measured angle and two tracks matched to the intended aircraft. Error is measured only on those samples.',
      'Shift counts clips with supported shift-only alerts. Base counts clips with nominal alerts. ED = equidistant. ES = equisolid.',
      'Moderate blur σ 0.42 → 0.85 px, rim loss 1.1 stops, ±0.38 px color shift. Strong blur σ 0.8 → 1.6 px, loss 2 stops, ±1.4 px.',
      'No added shot or read noise. Point spread and falloff are illustrative. Correlated samples do not establish an operational probability.']):
        p.word(31,837+i*46,line,19)
    p.im.save(out/('Sensitivity.png' if len(data)==len(jobs) else 'Partial.png'))
    save_json(out/'metrics.json',data)
if __name__=='__main__':
    for name in jobs:
        if (root/name/'run.json').exists() and (name in sys.argv or not (root/name/'metrics.json').exists()):inspect(name)
    table()
