"""Post-hoc same-frame CNN vs guarded motion analysis for the pitch sweep."""
from fisheye_score import out,score,score_clip,render,Fleet,read_json,save_json,np
from fisheye_breakdown import geometry
from tilted_run import folder_for,trials
from collections import Counter
import sys
from study_images import image,lens_image

def analyze(name):
    f,p,y=trials[name]
    folder=folder_for(name)
    baseline=score(f,name)
    geometry(folder)
    paired=folder/'motion'
    paired.mkdir(exist_ok=True)
    fleet=Fleet()
    total=Counter();metrics=[];residual=[];active=[];after=[]
    timing=[];routes=Counter();timing1=[];difference=[];same=[]
    for j in range(30):
        item=read_json(folder/f'{j:02d}.json')
        companion=read_json(folder/f'{j:02d}.paired.json')
        if name=='repeat':
            src=out/'190'
            prior=read_json(src/f'{j:02d}.json')
            frame0=image(src/f'{j:02d}.png')[0]
            frame1=image(folder/f'{j:02d}.png')[0]
            err=np.abs(frame0.astype('i2')-frame1.astype('i2'))
            difference.append(dict(index=j,mean=float(err.mean()),max=int(err.max()),over2=int((err.max(2)>2).sum())))
            same.extend(row['objects']==ref['objects'] for row,ref in zip(item['rows'],prior['rows'],strict=True))
        for n,(row,second) in enumerate(zip(item['rows'],companion,strict=True)):
            assert n==second['sequence_index'] and second['t']==row['t'] and second['frame']==row['frame']
            if n==19:assert row['crc']==second['crc']
            if n>=7:
                timing.append(second['inference_ms'])
                timing1.append(row['inference_ms'])
            row['objects']=second['camera_tracks']
            routes.update(o['route'] for o in row['objects'])
            row['inference_ms']=second['inference_ms']
            row.pop('latency_ms')
            row.pop('filtered')
            row.pop('withheld')
            row['crc']=second['crc']
        m,d=score_clip(item,fleet)
        if m['counts']['nominal_alerts']:active.append(j)
        if m['counts']['shift_alerts']:after.append(j)
        residual.extend(q['angle_deg'] for q in d['nominal'] if q['state']=='measured')
        total.update(m['counts']);metrics.append(m)
        save_json(paired/f'{j:02d}.json',item)
        save_json(paired/f'{j:02d}.score.json',d)
    saved=dict(totals=dict(total),clips=metrics,alarm_nominal=active,alarm_shift=after,
          alarm_shift_only=sorted(set(after)-set(active)),routes=dict(routes),
          nominal_ms=np.percentile(timing1,[50,95]).tolist(),motion_ms=np.percentile(timing,[50,95]).tolist(),
          measured_residual_deg=np.percentile(residual,[50,95]).tolist() if residual else None)
    save_json(paired/'summary.json',saved)
    geometry(paired)
    render(paired,metrics,folder)
    if name=='repeat':save_json(folder/'repeat.json',dict(equal_observation_lists=sum(same),sample_count=len(same),image_diffs=difference))
    print(name,baseline['totals']['confirmed'],dict(total),active,saved['alarm_shift_only'],saved['motion_ms'])

if __name__=='__main__':
    for arg in sys.argv[1:]:analyze(arg)
