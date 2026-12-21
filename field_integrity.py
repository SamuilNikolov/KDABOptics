"""Post-acquisition report sensitivity from frozen per-lens observations.

Only the synthetic comparison changes. The simulation, images, clock, tracker
and association votes are kept fixed. No I/O to control or report endpoints.
"""
from mount_run import out as mount
from sitegeo import np,ROOT,read_json,save_json
from flight import Fleet
from optics import lens_from_record
from fisheye_gallery import Plate,ink,pale,teal,gold,rail
from monitor import PersistentGate
import sys

out=ROOT/'Results/Integrity/Fields'
distances=np.array([0,10,20,40,80,160],float)
az=np.radians(np.arange(0,360,30))
axes=np.stack([np.sin(az),np.cos(az),np.zeros_like(az)],1)
offset=distances[:,None,None]*axes[None,:,:]
sets={'90°  +12°':('Fisheye/90','classifier'),'120°  +12°':('Fisheye/120','classifier'),
    '160°  +12°':('Fisheye/160','classifier'),'190°  +12°':('Fisheye/190','classifier'),
    '220°  +12°':('Fisheye/220','classifier'),
    '135°  clear':('Mount/site','enhanced'),'135°  moderate':('Mount/base','enhanced'),
    '190°  moderate':('Mount/broad','enhanced'),'135°  separated':('Mount/offset','enhanced'),
    '190°  separated':('Mount/offset190','enhanced'),'135°  cached':('Mount/cached','enhanced')}

def clip(path,j,fleet):
    obs=read_json(path/f'{j:02d}.json')
    score=read_json(path/f'{j:02d}.score.json')
    lenses=[lens_from_record(obs['calibration'],i) for i in range(6)]
    name=obs['plan']['subject']
    nominal=score['nominal']
    shifted=score['shifted']
    ts=np.array([o['t'] for o in nominal])
    actual=fleet.at(ts)[name][:,:3]
    assert len(ts)==15 and abs(np.diff(ts)-1/12).max()<1.e-6
    residual=np.full((len(ts),len(distances),len(az)),np.nan)
    supported=np.zeros(len(ts),bool)
    matched=[]
    for r,(a,b) in enumerate(zip(nominal,shifted,strict=True)):
        assert a['state']==b['state'] and a['n']==r+15
        assert [(k['camera'],k['track'],k['observed_px']) for k in a['per_lens']]==[
                (k['camera'],k['track'],k['observed_px']) for k in b['per_lens']]
        if a['state']!='measured':continue
        angles=[]
        for item in a['per_lens']:
            lens=lenses[item['camera']]
            ray,ok=lens.rays(item['observed_px'])
            assert ok
            vec=actual[r]-lens.eye+offset*float(r>=3)
            axes=np.cross(vec,ray)
            angles.append(np.degrees(np.arctan2(np.linalg.norm(axes,axis=-1),vec@ray)))
        residual[r]=np.median(angles,axis=0)
        # Independently check the two already scored runs through Monitor.
        assert abs(residual[r,0,0]-a['angle_deg'])<1.e-5
        assert abs(residual[r,3,3]-b['angle_deg'])<1.e-5
        pairs=set(map(tuple,score['matching'][r+8]['pairs']))
        supported[r]=sum((q['camera'],q['track']) in pairs for q in a['per_lens'])>=2
    gate=PersistentGate()
    beyond=residual>gate.threshold
    active=np.zeros_like(beyond)
    eligible=np.zeros(len(ts),bool)
    assert gate.consecutive==3 and max(np.diff(ts))<gate.max_gap
    for i in range(2,len(ts)):
        active[i]=np.all(beyond[i-2:i+1],axis=0)
        eligible[i]=np.all(supported[i-2:i+1])
    assert active[:,0,0].tolist()==[q['active'] for q in nominal]
    assert active[:,3,3].tolist()==[q['active'] for q in shifted]
    baseline=bool(active[:,0,0].any())
    # Count a supported departure only when three fresh post-change
    # associations from at least two lenses survived geometric matching.
    accepted=(active[5:]&eligible[5:,None,None]).any(axis=0)&(not baseline)
    assert not accepted[0].any()
    return dict(clip=j,subject=name,phase=obs['plan']['phase'],median_range_m=float(np.median(
        np.linalg.norm(actual-lenses[0].eye,axis=1))),nominal=baseline,supported=int(supported.sum()),
        available=bool(eligible[5:].any()),east40=bool(accepted[3,3]),directions=accepted.sum(1).tolist(),
        changed=active[3:].any(axis=0).sum(1).tolist())

def run():
    fleet=Fleet()
    out.mkdir(exist_ok=True,parents=True)
    scores={}
    for title,(where,group) in sets.items():
        path=ROOT/'Results'/where
        if not (path/'29.score.json').exists():continue
        rows=[clip(path,j,fleet) for j in range(30)]
        results=dict(layout=where,comparison=group,rows=rows,
            counts=np.array([q['directions'] for q in rows]).sum(0).tolist(),cases=len(az)*len(rows),
            support=sum(q['supported'] for q in rows),nominal=sum(q['nominal'] for q in rows),
            eligible=sum(q['available'] for q in rows),east40=sum(q['east40'] for q in rows))
        if where.startswith('Mount/'):
            ref=read_json(path/'metrics.json')
            assert results['support']==ref['total'] and results['east40']==len(ref['supported_shift_only'])
        scores[title]=results
        print(title,results['support'],results['eligible'],results['east40'],results['counts'])
    save_json(out/'profiles.json',dict(magnitude_m=distances.tolist(),azimuth_count=len(az),scores=scores))
    graph(scores)
def graph(scores):
    board=Plate(1620,1540)
    board.head('From optical coverage to a sustained alert','After track association, the simulated report shifts horizontally for one second. Each of 30 clips is evaluated at 12 equally spaced bearings.')
    board.word(31,135,'Nominal',20,pale,True)
    board.word(160,135,'Alert clips in the unshifted report run, counted once per clip.',20)
    board.word(31,172,'Eligible',20,pale,True)
    board.word(160,172,'Clips with at least three consecutive supported measurements after the shift, out of 30.',20)
    top=228
    groups=['classifier','enhanced']
    for j,group in enumerate(groups):
        title=['Original site   /   Classifier only   /   First event schedule','Detailed site   /   Paired motion   /   Second event schedule'][j]
        board.word(31,top,title,22,teal,True)
        top+=58
        for x,title in [(31,'Field'),(310,'Nominal'),(456,'Eligible')]+[(612+193*k,f'{int(d)} m') for k,d in enumerate(distances[1:])]:
            board.word(x,top,title,19,pale,True)
        top+=50
        for name,result in scores.items():
            if result['comparison']!=group:continue
            board.word(31,top,name,20,ink,True)
            board.word(310,top,str(result['nominal']),20,pale)
            board.word(456,top,str(result['eligible']),20,ink)
            for k,n in enumerate(result['counts'][1:]):
                x=612+193*k
                board.word(x,top,str(n),20,ink,True)
                board.bar(x,top+31,150,n/360,teal if not j else gold)
            top+=69
        top+=32
    for j,txt in enumerate([
        'Magnitude columns count supported shift-only cases out of 360. A case needs two matched views and three successive residuals over 1.5°.',
        'The 135° and 190° detailed layouts tilt up 25° and 12° respectively. Separated and cached rows include moderate optical losses.',
        'Each group uses a different schedule and image detector. Reusing the same images does not create independent samples.']):
        board.word(31,1356+43*j,txt,18,pale)
    board.im.save(out/('Sensitivity.png' if len(scores)==len(sets) else 'Partial.png'))

if __name__=='__main__':run()
