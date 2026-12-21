"""Run the unmodified association and alert policy with the learned RGB proposal filter."""
from proposals import ImageTracker,Classifier
from study_images import locations,image,save_json,read_json
from integrity import folder,observe,score,lens_from_record

def compare():
    _,src,_=locations()
    tracker=ImageTracker(Classifier())
    info=read_json(folder/'experiment.json')
    detectors=[]
    calibration=[]
    for m in read_json(folder/'cameras.json'):
        i=m['frame']
        atlas,crc=image(src/f'{i:04d}.png')
        assert crc==m['png_crc32']
        detectors.append(dict(frame=i,warmup=i<7,png_crc32=crc,objects=tracker.step(atlas)))
        calibration.append((i,m['time_s'],[lens_from_record(m,k) for k in range(6)]))
    save_json(folder/'cnn_detections.json',detectors)
    report={}
    for name in info['cases']:
        rows,locks=observe(info['ids'],calibration,detectors,read_json(folder/f'{name}.json'))
        report[name]={k:score(v,info['start_s']) for k,v in rows.items()}
    save_json(folder/'cnn_comparison.json',dict(locks=locks,reports=report))
    audit()
    print('Nominal valid frames, active alerts',[(k,q['valid'],q['active_frames']) for k,q in report['nominal'].items()])
    print('A320neo',[(k,q['A320neo']['first_delay_s']) for k,q in report.items()])

def audit():
    # Post-hoc only. Distinct from training labels and unavailable to the monitor.
    from score_motion import project_hull
    from airframe_pose import envelope
    from study_images import frames
    import numpy as np
    hulls={k:np.array(v['hull']) for k,v in read_json('Data/gear.json').items()}
    onset=read_json(folder/'experiment.json')['start_s']
    locks=read_json(folder/'cnn_comparison.json')['locks']
    stats={}
    for (meta,_),row in zip(frames(),read_json(folder/'cnn_detections.json'),strict=True):
        if meta['time_s']<onset:continue
        for lock in locks:
            cam=lock['camera']
            key=lock['id']
            q=next((x for x in row['objects'] if x['camera']==cam and x['track']==lock['track']),None)
            if q is None:continue
            stat=stats.setdefault(key,dict(observations=0,geometric_matches=0))
            stat['observations']+=1
            state=meta['aircraft'][key]
            target=project_hull(lens_from_record(meta,cam),state,envelope(key,state,hulls[key]))
            if target and np.linalg.norm(np.subtract(target['center'],q['center']))<=max(4,.45*target['size']):
                stat['geometric_matches']+=1
    print(stats)
    save_json(folder/'cnn_lock_check.json',stats)

if __name__=='__main__':compare()
