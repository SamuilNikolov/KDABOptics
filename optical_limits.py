"""Separate image support on final from the ability to identify a report discrepancy."""
import csv
from mast_capture import out,reference,read_json,save_json,np
from field_integrity import distances
from monitor import PersistentGate
from fisheye_gallery import Plate,teal,pale,ink,gold,crop,Fleet

def summaries(folder):
    baseline=read_json(folder/'directional.json')
    rows=[]
    for j,clip in enumerate(baseline['clips']):
        assert j==clip['clip']
        score=read_json(folder/f'{j:02d}.score.json')
        angles=[]
        for r in score['nominal']:
            if r['state']!='measured':continue
            matches=set(map(tuple,score['matching'][r['n']-7]['pairs']))
            if sum((q['camera'],q['track']) in matches for q in r['per_lens'])>=2:
                angles.append(r['angle_deg'])
        assert len(angles)==clip['supported']
        d=clip['median_range_m']
        rows.append(dict(subject=clip['subject'],phase=clip['phase'],j=j,median_range_m=d,
             supported=len(angles),nominal=clip['nominal'],residual_p95_deg=float(np.percentile(angles,95)) if angles else None,
             ideal_40m_deg=float(np.degrees(np.arctan2(40,d))),
             ideal_threshold_m=float(d*np.tan(np.radians(PersistentGate().threshold))),
             eligible=clip['available'],counts=clip['directions']))
    assert np.sum([r['counts'] for r in rows],axis=0).tolist()==baseline['directional']
    return rows
def report():
    paths={'ring':reference/'135','approach':out/'pair','higher':out/'pair_raised','sector':out/'sector'}
    results={k:summaries(p) for k,p in paths.items() if (p/'directional.json').exists()}
    save_json(out/'Limits.json',dict(layouts=results,threshold_deg=PersistentGate().threshold,magnitudes_m=distances.tolist()))
    with (out/'Limits.csv').open('w',newline='') as f:
        w=csv.writer(f)
        names=[n for n in results['ring'][0] if n!='counts']
        w.writerow(['layout',*names,*[f'{x:g}m_of_12' for x in distances]])
        for k,rows in results.items():
            for r in rows:w.writerow([k,*(r[n] for n in names),*r['counts']])
    p=Plate(1580,1226)
    p.head('Good tracking can still miss a position discrepancy','Final approach from the 1.5 m MicaPlex mount with two 30° views and four 190° fisheyes. The comparison gate is fixed at 1.5° for three samples.')
    rows=[r for r in results['approach'] if r['phase']=='final']
    counts=np.sum([r['counts'] for r in rows],axis=0)
    assert len(rows)==5
    for i,(text,value,color) in enumerate([
        ('Matched observations',f"{sum(r['supported'] for r in rows)} / 75",teal),
        ('Alerts at 40 m',f"{counts[3]} / 60",gold),('Alerts at 80 m',f"{counts[4]} / 60",ink),
        ('Alerts at 160 m',f"{counts[5]} / 60",ink)]):
        x=35+i*391
        p.word(x,153,text,21,pale)
        p.word(x,196,value,37,color,True)
    titles=['Target','Sensor 0   /   4×','Range','Support','Residual','40 m angle','40 m','80 m','160 m']
    cols=[35,202,494,658,815,979,1195,1324,1451]
    for x,label in zip(cols,titles):p.word(x,309,label,19,pale,True)
    fleet=Fleet()
    for i,r in enumerate(rows):
        y=374+123*i
        _,patch,_=crop(fleet,out/'pair',r['j'],0)
        p.photo(patch.crop((4,7,64,29)),202,y-15,240,88,True)
        p.word(35,y+12,r['subject'],22,ink,True)
        p.word(494,y+12,f"{r['median_range_m']/1000:.2f} km",20,ink)
        p.word(658,y+12,f"{r['supported']} / 15",21,teal,True)
        p.word(815,y+12,f"{r['residual_p95_deg']:.3f}°",20,ink)
        p.word(979,y+12,f"{r['ideal_40m_deg']:.2f}°",20,gold)
        p.bar(979,y+47,124,min(1,r['ideal_40m_deg']/1.5),gold)
        for x,n in zip(cols[6:],r['counts'][3:]):p.word(x,y+12,f'{n} / 12',19,ink)
    for j,s in enumerate([
        'Support requires two matched tracks. Residual is the p95 angular error on supported nominal moments. Range is the median slant range during scoring.',
        'An ideal 40 m transverse shift subtends arctan(40 / range). Even in this favorable direction the angle is below 1.5° for every target shown.',
        'The last three columns count sustained alerts with two matching tracks for 12 horizontal directions. The observations stay fixed across these tests.',
        'The samples reuse five short clips. These results characterize the simulated geometry and chosen gate. They cannot establish operational performance.']):
        p.word(35,1011+47*j,s,18,pale)
    p.im.save(out/'Limits.png')
    print('Final',sum(r['supported'] for r in rows),'of 75. Alert counts of 60:',counts.tolist())
if __name__=='__main__':report()
