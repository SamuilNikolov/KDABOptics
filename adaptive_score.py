"""Original and experimental detector costs on synchronized, matched-noise renders."""
from adaptive_trial import original,out,read_json,save_json,np
from fisheye_gallery import Plate,ink,teal,gold,pale
from collections import Counter
import csv

def extract(folder):
    metrics=read_json(folder/'metrics.json')
    scores=read_json(folder/'directional.json')
    totals=read_json(folder/'summary.json')['totals']
    unique=Counter()
    times=[]
    overload=0
    frames=0
    for j in range(30):
        rows=read_json(folder/f'{j:02d}.json')['rows']
        for r in rows[7:]:
            times.append(r['inference_ms'])
            unique.update(c for i,c in r['filtered'])
            overload+=len(set(r['withheld']))
            frames+=bool(r['withheld'])
    assert len(times)==690 and np.allclose(np.percentile(times,[50,95]),metrics['inference_ms'])
    return dict(support=metrics['total'],sustained=metrics['qualified'],unverified=metrics['stages'].get('unverified',0),
        nominal=len(metrics['nominal']),alerted_40m=scores['directional'][3],
        unmatched=totals['observations']-totals.get('near_hull',0),persistent_unmatched=totals['persistent']-totals.get('persistent_near',0),
        overload=overload,frames_with_overload=frames,median_ms=metrics['inference_ms'][0],p95_ms=metrics['inference_ms'][1],
        over_budget=int(np.sum(np.asarray(times)>1000/12)),thresholds=dict(unique),
        by_phase=np.sum(np.array(metrics['support']).reshape(5,6),axis=0).tolist(),clips=metrics['support'])

def compare():
    data={}
    out.mkdir(parents=True,exist_ok=True)
    for e in (0,65000,8000,1150):
        for a in (135,190):
            key=f'noise{e}_{a}' if e else str(a)
            if not (out/key/'directional.json').exists():continue
            record=dict(angle=a,noise=e,baseline=extract(original/key),adaptive=extract(out/key))
            change=np.subtract(record['adaptive']['clips'],record['baseline']['clips'])
            record.update(gained=int((change>0).sum()),lost=int((change<0).sum()),total_change=int(change.sum()))
            data[key]=record
            print(key,record['total_change'],record['adaptive']['support'],round(record['adaptive']['p95_ms'],2),record['adaptive']['nominal'])
    if not data:return
    save_json(out/'Results.json',data)
    with (out/'Comparison.csv').open('w',newline='') as f:
        w=csv.writer(f)
        names=[k for k in next(iter(data.values()))['baseline'] if k not in ('thresholds','by_phase','clips')]
        w.writerow(['trial','method',*names,'roll','climb','downwind','final','rollout','taxi'])
        for key,info in data.items():
            for m in ('baseline','adaptive'):
                q=info[m]
                w.writerow([key,m,*(q[k] for k in names),*q['by_phase']])
    p=Plate(1720,445+132*len(data))
    p.head('Recovering observations in noisy images','Each detector saw the same flight times, lens response and noise indices. All 30 archived sensor images per trial passed CRC checks against the reference.')
    x=[32,173,340,635,795,964,1117,1263,1418,1557]
    for col,h in zip(x,['Field','Noise scale','Supported  /  450','Unverified','Unmatched','Overload','Nominal','40 m','Median','p95']):
        p.word(col,148,h,19,pale,True)
    for i,(k,r) in enumerate(data.items()):
        y=202+132*i
        p.word(32,y,f"{r['angle']}°",23,ink,True)
        p.word(173,y,f"{r['noise']:,} e⁻" if r['noise'] else 'Off',21,ink)
        for j,label in enumerate(('baseline','adaptive')):
            q=r[label];yp=y+j*51
            color=teal if j else pale
            p.word(340,yp,'Adaptive' if j else 'Original',18,color)
            p.bar(430,yp+7,127,q['support']/450,color)
            p.word(572,yp,q['support'],19,color,True)
            for col,key in zip(x[3:8],['unverified','unmatched','frames_with_overload','nominal','alerted_40m']):
                p.word(col,yp,f'{q[key]:,}',18,color)
            for col,key in zip(x[8:],['median_ms','p95_ms']):
                p.word(col,yp,f'{q[key]:.1f} ms',18,gold if q[key]>1000/12 else color)
        p.d.line((31,y+100,1688,y+100),'#294052')
    for i,t in enumerate([
        'Support needs two tracks matched to the subject. Unverified counts measurements lacking that support. Unmatched counts proposals without a geometric match.',
        'Overload counts frames withholding at least one lens out of 690 after warmup. Nominal counts clips with any alert. The 40 m test has 360 directional cases.',
        'Median and p95 cover detector and image tracking time. These stepped offline runs allow buffering. Timings exclude capture, display, reports and network delay.',
        'Each detector uses the same trained weights. The experimental filter adapts the threshold on busy lenses. These results do not constitute independent validation.']):
        p.word(32,211+132*len(data)+49*i,t,17,pale)
    p.im.save(out/'Comparison.png')
if __name__=='__main__':compare()
