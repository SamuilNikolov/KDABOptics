"""Compare targeted six-lens combinations on two schedules at matched virtual heights."""
from airport_trial import out,reference,np,read_json,save_json,cases,ROOT
from mast_capture import out as original
from physical_summary import paired
from fisheye_gallery import Plate,gold,teal,pale,ink
from airport_layout import names,design
import csv

groups={
    'low':dict(ring=reference/'135',approach=original/'pair',sector=original/'sector_low',
               split=out/'split',opposed=out/'opposed'),
    'high':dict(ring=original/'raised',approach=original/'pair_raised',sector=original/'sector',
                split=out/'split_raised',opposed=out/'opposed_raised'),
    'other':{name:out/('transfer_'+name) for name in names}}
titles={'low':'1.5 m above roof   /   primary times','high':'6 m above roof   /   primary times',
        'other':'6 m above roof   /   alternate times'}
desc={'ring':'6 × 135°','approach':'30° + 190°','sector':'46° + 190°','split':'30° + 150° + 230°','opposed':'30° + 190°'}
def gather(group):
    folder=groups[group]
    h=1.5 if group=='low' else 6
    result={}
    reference_plan=None
    for n,path in folder.items():
        if not (path/'directional.json').exists():continue
        d=read_json(path/'directional.json')
        plan=read_json(path/'plan.json')
        if n!='ring' or group!='low':
            assert plan['height_m']==h and plan['layout']==design(n,h)
        for k in ('response','windows'):
            if reference_plan:assert plan[k]==reference_plan[k]
        reference_plan=plan
        assert len(d['clips'])==30 and sum(d['by_phase'])==sum(d['by_aircraft'])==d['support']
        assert all(r['subject']==w['subject'] and r['phase']==w['phase'] for r,w in zip(d['clips'],plan['windows'],strict=True))
        result[n]=d
    return result

def board(data):
    valid=[k for k,q in data.items() if q]
    if not valid:return
    count=sum(len(data[k]) for k in valid)
    b=Plate(1820,365+105*len(valid)+count*60)
    b.head('Which six-camera arrangement holds up?', 'Five simulated aircraft and 30 matched clips per layout. Each phase contributes 75 scored moments. All views use 1024 px sensors on a 12 cm radius mount.')
    x=[32,211,459,819,944,1048,1182,1287,1400,1499,1615,1721]
    y=149
    for group in valid:
        selected=data[group]
        title=titles[group]
        b.word(x[0],y,title,22,teal,True)
        if len(selected)==5:
            y1=max(q['support'] for q in selected.values())
            b.word(1784,y+3,f"Highest two-track count    {y1} of 450",18,teal,True,'rt')
        for col,s in zip(x,['Layout','Full fields','Matched tracks  /  450','Roll','Climb','Downwind','Final','Rollout','Taxi','Error','Quiet*','40 m']):
            b.word(col,y+42,s,18,pale,True)
        y+=86
        for n,q in selected.items():
            if n=='ring':b.d.rectangle((18,y-9,1800,y+41),'#1a3346')
            b.word(32,y,n.capitalize(),21,ink,True)
            b.word(211,y+2,desc[n],18,pale)
            b.bar(459,y+10,268,q['support']/450,teal)
            b.word(748,y,q['support'],21,teal,True)
            for col,m in zip(x[3:9],q['by_phase']):
                b.word(col,y,m,20,ink)
                b.bar(col,y+26,70,m/75,teal)
            b.word(1499,y,f"{q['angles_deg'][1]:.2f}°" if q['angles_deg'] else '–',18,ink)
            b.word(1615,y,30-q['nominal'],20,pale if not q['nominal'] else gold)
            b.word(1721,y,q['directional'][3],20,gold,True)
            y+=60
        y+=19
    for j,s in enumerate([
        'Support requires two measured image tracks matched to the subject. Error is the p95 residual on those measurements. *Quiet counts nominal clips without an alert, out of 30.',
        'The 40 m column counts supported alerts after introducing a synthetic horizontal report shift in each of 12 directions, across 30 clips. Denominator 360.',
        'Approach and sector point four wide views at the four intercardinal directions. Split and opposed use two nearly parallel forward views and two opposite rear views.',
        'The alternate times do not overlap the primary clips for the same subject. All use the same airport, lighting and flight paths. These are exploratory comparisons.']):
        b.word(32,y+12+j*43,s,17,pale)
    b.im.save(out/'Layouts.png')
def report():
    out.mkdir(exist_ok=True,parents=True)
    data={k:gather(k) for k in groups}
    comparisons={}
    with (out/'Layouts.csv').open('w',newline='') as stream:
        w=csv.writer(stream)
        w.writerow(['group','preset','supported','unverified','clips_12_of_15','nominal_alerts_of_30',
                    'roll','climb','downwind','final','rollout','taxi','10m','20m','40m','80m','160m','median_deg','p95_deg'])
        for g,nameset in data.items():
            comparisons[g]={}
            for n,q in nameset.items():
                w.writerow([g,n,q['support'],q['unverified'],q['sustained'],q['nominal'],*q['by_phase'],*q['directional'][1:],*q['angles_deg']])
                if 'ring' in nameset:comparisons[g][n]=paired(q,nameset['ring'])
                print(g,n,q['support'],q['by_phase'],q['nominal'],q['directional'][3])
    board(data)
    save_json(out/'Layouts.json',dict(scores=data,against_ring=comparisons))
if __name__=='__main__':report()
