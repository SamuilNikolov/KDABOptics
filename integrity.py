"""Evaluate independent optical tracks and separate report files. No truth file is opened."""
from collections import Counter,defaultdict
from sitegeo import ROOT,read_json,save_json,np
from optics import lens_from_record
from monitor import Monitor,PersistentGate
folder=ROOT/'Results/Integrity'

def observe(ids,calibration,detections,reports,drop_frames=()):
    observer=Monitor(ids)
    rows=defaultdict(list)
    for (i,t,lenses),row,states in zip(calibration,detections,reports,strict=True):
        if i!=row['frame']:raise ValueError('frame mismatch')
        if row['warmup']:continue
        data=observer.step(t,lenses,row['objects'] if i not in drop_frames else [],states)
        if data:
            for key,r in data.items():
                rows[key].append(dict(r,frame=i))
    locks=[dict(id=k,camera=i,track=tr,votes=n) for (i,k),(tr,n) in sorted(observer.locks.items())]
    return dict(rows),locks

def score(rows,onset,deg=1.5,persistence=3):
    policy=PersistentGate(deg,persistence)
    alerts=[];measured=[];states=Counter()
    for row in rows:
        active=policy.update(row)
        if row['t']<onset:continue
        states[row['state']]+=1
        if row['angle_deg'] is not None:measured.append(row['angle_deg'])
        if active:alerts.append(row)
    return dict(state_counts=states,valid=len(measured),active_frames=len(alerts),
        first_delay_s=round(alerts[0]['t']-onset,6) if alerts else None,
        first_alert={k:alerts[0][k] for k in ('id','t','angle_deg','pixel_error','views')} if alerts else None,
        angle_p50_p95_max_deg=np.percentile(measured,[50,95,100]).tolist() if measured else None)

def evaluate():
    experiment=read_json(folder/'experiment.json')
    target=experiment['target']
    onset=experiment['start_s']
    ids=experiment['ids']
    detections=read_json('Results/detections.json')['frames']
    sensors=read_json(folder/'cameras.json')
    if [r['png_crc32'] for r in detections]!=[r['png_crc32'] for r in sensors]:
        raise ValueError("detections and calibration refer to different images")
    calibration=[(m['frame'],m['time_s'],[lens_from_record(m,i) for i in range(6)]) for m in sensors]
    summary=dict(target=target,start_s=onset,settings=dict(acquisition_scored_frames=8,gate_deg=2.,minimum_views=2,
        threshold_deg=1.5,consecutive=3,max_gap_s=.16),cases={},thresholds={})
    records={}
    for case in experiment['cases']+['optical_gap']:
        values=read_json(folder/((case if case!='optical_gap' else 'step')+'.json'))
        gap=range(19,25) if case=='optical_gap' else ()
        rows,locks=observe(ids,calibration,detections,values,gap)
        if case=='nominal':
            summary['locks']=locks
            summary['nominal_by_id']={k:score(v,onset) for k,v in rows.items()}
            save_json(folder/'nominal_observations.json',rows)
        else:assert locks==summary['locks']
        series=rows[target]
        records[case]=series
        summary['cases'][case]=score(series,onset)
        summary['thresholds'][case]={str(deg):score(series,onset,deg)['first_delay_s'] for deg in [.25,.5,.75,1,1.25,1.5,2,3,4,5,6,7,8]}
        print(case,summary['cases'][case]['state_counts'],summary['cases'][case]['first_delay_s'],summary['cases'][case]['angle_p50_p95_max_deg'])
    save_json(folder/'observations.json',records)
    save_json(folder/'summary.json',summary)
    return records,summary

def plot(records,summary):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MultipleLocator
    onset=summary['start_s']
    styles=[('nominal','Nominal','#293850'),('step','40 m east','#b04910'),('drift','East drift','#006d74'),
            ('rotating','Rotating','#674da0'),('diverging','North acceleration','#a13358'),('delayed','Four frames late','#2063a5')]
    with plt.rc_context({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,
                         'axes.spines.left':False,'axes.edgecolor':'#bbc3ce','text.color':'#192e44','axes.labelcolor':'#405065',
                         'xtick.color':'#405065','ytick.color':'#405065','xtick.major.size':0,'ytick.major.size':0}):
        fig,ax=plt.subplots(2,3,figsize=(13.8,6.9),sharex=True,sharey=True)
        fig.subplots_adjust(left=.062,right=.977,bottom=.21,top=.79,wspace=.14,hspace=.42)
        fig.text(.06,.913,'MicaPlex   /   Optical consistency during an A320neo departure',fontsize=18,weight='bold')
        fig.text(.06,.862,'Angular residual in degrees, median across locked views. The dashed threshold must be exceeded on three consecutive frames.',fontsize=11)
        for panel,(key,title,color) in zip(ax.flat,styles):
            values=records[key]
            delay=summary['cases'][key]['first_delay_s']
            xs=[r['t']-onset for r in values]
            ys=[r['angle_deg'] for r in values]
            panel.grid(axis='y',color='#e2e7ed',linewidth=.8)
            panel.axhline(1.5,color='#536174',ls='--',lw=1.)
            panel.axvline(0,color='#bdc6cf',lw=1)
            panel.plot(xs,ys,color=color,lw=2.2)
            if delay is not None:
                panel.scatter(delay,ys[np.argmin(abs(np.array(xs)-delay))],s=66,facecolors=color,edgecolors='white',linewidths=1.5,zorder=5)
            panel.text(0,1.045,title,transform=panel.transAxes,color=color,weight='bold',fontsize=11)
            panel.text(1,1.045,'No alert' if delay is None else f'Alert +{delay:.2f} s',ha='right',transform=panel.transAxes,color=color)
            panel.set_xlim(-.25,2.5);panel.set_ylim(0,10)
            panel.xaxis.set_major_locator(MultipleLocator(.5))
        fig.text(.52,.13,'Seconds from change in the synthetic report',fontsize=11,ha='center')
        fig.text(.06,.064,'All six views share one optical centre. A 40 m shift along the sightline produces the nominal curve. Missing reports are scored separately.',fontsize=10)
        fig.text(.06,.029,'KDAB    /    synthetic test    /    12 Hz    /    1024 px lenses    /    eight frames for association    /    30 post-change frames    /    one pass',color='#526070',fontsize=9)
        fig.savefig(ROOT/'Results/Integrity.png',dpi=120)
        plt.close(fig)

if __name__=='__main__':
    plot(*evaluate())
