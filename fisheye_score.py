"""Validate captured FOV, frozen frames and common timing before association scoring."""
from collections import Counter,defaultdict
from sitegeo import ROOT,np,read_json,save_json
from fisheye_run import out,angles,plan
from fisheye_geometry import rig
from range_score import score_clip,render
from study_images import image
from flight import Fleet
from optics import lens_from_record
import hashlib,sys,zlib

def validate(item,idx,field,folder,lenses):
    expected=plan()[idx]
    assert expected==item['plan']
    rows=item['rows']
    assert len(rows)==30
    times=np.array([q['t'] for q in rows])
    err=float(np.max(abs(times-(expected['start_s']+np.arange(30)/12))))
    assert err<1.e-6
    for key in ('frame','serial'):assert np.all(np.diff([q[key] for q in rows])==1)
    f=item['calibration']
    assert f['edge']==1024 and f['cube']==1536 and f['grid']==2 and f['step_hz']==12
    assert not f['layered'] and not f['shutter_ms']
    for i,c in enumerate(f['cameras'].values()):
        assert c['fov']==field and not c['focal_override_px'] and not c['direct'] and not any(c['k'])
        assert c['cx']==c['cy']==511.5 and c['ev']==14 and c['electrons']==0
        l=lens_from_record(f,i)
        assert np.linalg.norm(l.R-lenses[i].R)<1.e-6 and np.linalg.norm(l.eye-lenses[i].eye)<.002
    arr=image(folder/f'{idx:02d}.png')[0]
    assert zlib.crc32(arr)==rows[19]['crc']
    assert arr.shape==(2048,3072,3)
    return err

def score(field,trial=None):
    folder=out/str(field) if not trial else out/trial/str(field)
    run=read_json(folder/'run.json')
    design=read_json(folder/'design.json')
    assert len(run['windows'])==30 and design['fov']==field
    assert run['sha256']==design['sha256']==read_json(out/'190/design.json')['sha256']
    assert run['sha256']['circuits.json']==hashlib.sha256((ROOT/'Data/circuits.json').read_bytes()).hexdigest()
    plan_items=plan()
    assert design['plan']==plan_items
    fleet=Fleet();lenses=rig()
    if trial:
        from tilted_run import trials
        from optics import axes
        f,pitch,yaw=trials[trial]
        assert (f,pitch,yaw)==(design['fov'],design['pitch'],design['yaw'])
        for i,lens in enumerate(lenses):
            lens.R=axes(read_json('Data/rig.json')['heading_deg']+i*60+yaw,pitch)
    groups=defaultdict(Counter)
    metrics=[];timing=[];angles_deg=[];nominal_flags=[];shift_flags=[]
    for idx,window in enumerate(run['windows']):
        item=read_json(folder/f'{idx:02d}.json')
        assert all(window[k]==v for k,v in plan_items[idx].items())
        timing.append(validate(item,idx,field,folder,lenses))
        if field!=190 or trial:
            base=read_json(out/f'190/{idx:02d}.json')
            assert [q['t'] for q in base['rows']]==[q['t'] for q in item['rows']]
            for a in [base,item]:
                for cam in a['calibration']['cameras'].values():
                    cam.pop('fov')
                    if trial:
                        for axis in ('forward','right','up'):cam.pop(axis)
            assert base['calibration']==item['calibration']
            item=read_json(folder/f'{idx:02d}.json')
        measured,detail=score_clip(item,fleet)
        save_json(folder/f'{idx:02d}.score.json',detail)
        metrics.append(measured)
        for g in ['all',window['phase'],window['subject']]:
            groups[g].update(measured['counts'])
        if measured['counts']['nominal_alerts']:nominal_flags.append(idx)
        if measured['counts']['shift_alerts']:shift_flags.append(idx)
        angles_deg.extend(q['angle_deg'] for q in detail['nominal'] if q['state']=='measured')
    clean=set(shift_flags)-set(nominal_flags)
    render(folder,metrics)
    total=groups['all']
    assert total['total']==690 and total['monitor_frames']==450
    data=dict(fov=field,pitch=design.get("pitch",12),yaw=design.get("yaw",0),max_t_error_s=max(timing),totals=dict(total),by_group=dict(groups),clips=metrics,
              measured_residual_deg=np.percentile(angles_deg,[50,95]).tolist() if angles_deg else None,
              alarm_nominal=nominal_flags,alarm_shift=shift_flags,alarm_shift_only=sorted(clean),
              retries=sum(q['attempts']-1 for q in run['windows']))
    save_json(folder/'summary.json',data)
    print(field,dict(total),data['measured_residual_deg'],nominal_flags,sorted(clean))
    return data

if __name__=='__main__':
    for name in sys.argv[1:]:
        if name.isdigit():
            assert int(name) in angles
            score(int(name))
        else:
            from tilted_run import trials
            score(trials[name][0],name)
