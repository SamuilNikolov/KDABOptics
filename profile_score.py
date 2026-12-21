"""Compare the disjoint event schedule across calibrated radial projections."""
from profile_run import out,designs,settings,validate,read_json,save_json,np
from range_score import score
from study_images import image
from fisheye_gallery import Plate,ink,pale,teal,gold
from optical_calibration import profiles
from collections import Counter
import copy,zlib,sys

def check(name):
    folder=out/name
    manifest=read_json(folder/'plan.json')
    assert all(manifest[k]==v for k,v in settings(name).items())
    baseline=out/'equidistant'
    assert manifest['sha256']==read_json(baseline/'plan.json')['sha256']
    run=read_json(folder/'run.json')
    assert run['sha256']==manifest['sha256']
    assert len(run['windows'])==len(manifest['windows'])==30
    reference=None
    durations=[]
    for j,expected in enumerate(manifest['windows']):
        item=read_json(folder/f'{j:02d}.json')
        assert item['plan']==expected
        rows=item['rows']
        clock=[q['t'] for q in rows]
        assert len(clock)==30 and np.max(abs(expected['start_s']+np.arange(30)/12-clock))<1.e-6
        for k in ('frame','serial'):assert np.all(np.diff([q[k] for q in rows])==1)
        if reference is None:
            reference=item['calibration']
            validate(reference,manifest)
        assert item['calibration']==reference
        raw=image(folder/f'{j:02d}.png')[0]
        assert zlib.crc32(raw)==rows[19]['crc'] and raw.shape==(2048,3072,3)
        durations.extend(r['inference_ms'] for r in rows[7:])
        if name=='equidistant':continue
        base=read_json(baseline/f'{j:02d}.json')
        assert clock==[r['t'] for r in base['rows']]
        assert item['plan']==base['plan']
        def fixed(cal):
            result=copy.deepcopy(cal)
            for c in result['cameras'].values():
                for k in ['fov','k','up','right','forward']:c.pop(k)
            return result
        assert fixed(reference)==fixed(base['calibration'])
    return summarize(name,folder,run,durations)

def summarize(name,folder,run,durations):
    score(folder)
    angles=[];support=[];quiet=[];changed=[];driven=[];stages=Counter()
    for j in range(30):
        detail=read_json(folder/f'{j:02d}.score.json')
        nominal=detail['nominal'];shifted=detail['shifted']
        assert len(nominal)==len(shifted)==15
        states=[]
        for r in nominal:
            n=r['n']
            pairs=set(map(tuple,detail['matching'][n-7]['pairs']))
            votes=sum((q['camera'],q['track']) in pairs for q in r['per_lens'])
            aligned=r['state']=='measured' and votes>=2
            if aligned:angles.append(r['angle_deg'])
            states.append(aligned)
            stages['supported' if aligned else 'unverified' if r['state']=='measured' else r['state']]+=1
        support.append(sum(states))
        if any(r['active'] for r in nominal):quiet.append(j)
        if any(r['active'] for r in shifted):changed.append(j)
        if any(k>=5 and r['active'] and all(states[k-2:k+1]) for k,r in enumerate(shifted)):driven.append(j)
    base=read_json(folder/'summary.json')
    assert base['totals']['confirmed']==sum(support) and sum(stages.values())==450
    assert base['totals']['available']==sum(support)+stages['unverified']
    summary=dict(name=name,support=support,total=sum(support),stages=dict(stages),qualified=sum(n>=12 for n in support),
                nominal=quiet,changed=changed,shift_only=sorted(set(changed)-set(quiet)),
                supported_shift_only=sorted(set(driven)-set(quiet)),inference_ms=np.percentile(durations,[50,95]).tolist(),
                supported_angle_deg=np.percentile(angles,[50,95]).tolist() if angles else [],
                retries=sum(r['attempts']-1 for r in run['windows']))
    save_json(folder/'metrics.json',summary)
    print(summary)
    return summary

def compare(names):
    rows=[read_json(out/name/'metrics.json') for name in names]
    fields=[35,300,482,854,1020,1204,1348,1470]
    board=Plate(1620,352+91*len(rows))
    board.head('Changing the optics at new points in the circuit','Thirty different 2.5 s windows from the same five simulated flights. Each layout uses six sensors with the same image tracker.')
    for x,h,s in zip(fields,['Projection','Field / pitch','Two-view support','Sustained','Residual','Unverified','Nominal','Shift'],
        ['radial model','degrees','scored frames  /  450','clips  /  30','median  /  p95','moments','clips','clips']):
        board.word(x,141,h,19,ink,True)
        board.word(x,170,s,16)
    for j,(key,q) in enumerate(zip(names,rows)):
        y=222+91*j
        if key=='tilted':board.d.rectangle((20,y-17,1599,y+58),'#1b3043')
        lab=key.capitalize() if key in profiles else dict(wide='Equidistant',tilted='Equidistant',mixed='Alternating A',reverse='Alternating B')[key]
        board.word(35,y,lab,22,ink,True)
        _,f,p=designs[key]
        label=str(f[0]) if len(set(f))==1 else f'{f[0]}+{f[1]}'
        board.word(300,y+3,f'{label} / +{p}',19)
        board.bar(482,y+11,263,q['total']/450,teal)
        board.word(760,y+1,q['total'],22,teal,True)
        board.word(854,y+1,q['qualified'],22,ink,True)
        a,b=q['supported_angle_deg']
        board.word(1020,y+3,f'{a:.2f}° / {b:.2f}°',18,ink)
        board.word(1204,y+2,q['stages'].get('unverified',0),20)
        board.word(1348,y+2,len(q['nominal']),20,gold if q['nominal'] else pale)
        board.word(1470,y+2,len(q['supported_shift_only']),20,gold,True)
    for i,line in enumerate([
        'Sustained requires 12 of 15 scored moments. Residuals use only measurements supported by two matched hulls. Unverified measurements lack that support.',
        'Shift counts clips with three supported measurements over 1.5° after a 40 m eastward report change and no nominal alert. Nominal counts any alert.',
        'Alternating A starts with 120° on camera 0. B starts with 190°. Both use equidistant lenses. This comparison uses one site, one weather state and the same routes.']):
        board.word(34,224+91*len(rows)+i*35,line,17)
    board.im.save(out/('Transfer.png' if len(rows)==len(designs) else 'Partial.png'))
    save_json(out/'comparison.json',rows)

if __name__=='__main__':
    for key in sys.argv[1:]:check(key)
    if not sys.argv[1:]:compare([name for name in designs if (out/name/'metrics.json').is_file()])
