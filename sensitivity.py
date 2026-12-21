"""Direction-dependent sensitivity of a fixed set of image observations, after association.

This experiment only changes the simulated report after acquisition. Run integrity.py first.
The minimum is a discrete sweep for this one clip and detector. It is not a receiver spec.
"""
from sitegeo import np, enu,read_json,save_json,ROOT
from optics import lens_from_record
from integrity import folder
def scan():
    spec=read_json(folder/'experiment.json')
    target=spec['target']
    meta=read_json(folder/'cameras.json')
    nominal=read_json(folder/'nominal.json')
    rows=read_json(folder/'observations.json')['nominal']
    summary=read_json(folder/'summary.json')
    params=summary['settings']
    headings=np.arange(0,360,5)
    ranges=np.arange(0,61)
    rad=np.radians(headings)
    offsets=np.column_stack([np.sin(rad),np.cos(rad),np.zeros_like(rad)])[:,None,:]*ranges[None,:,None]
    count=np.zeros(offsets.shape[:2],int)
    times=np.full_like(count,np.inf,float)
    onset=spec['start_s']
    last=None
    for row in rows:
        i=row['frame'];t=row['t']
        if last is not None and t-last>params['max_gap_s']:count.fill(0)
        last=t
        if row['state']!='measured':
            count.fill(0)
            continue
        base=nominal[i][target]
        reported=enu(base['lon'],base['lat'],base['h'])+(offsets if t>=onset else 0)
        errors=[]
        for v in row['per_lens']:
            sensor=lens_from_record(meta[i],v['camera'])
            observed,good=sensor.rays(v['observed_px'])
            assert good
            expected=reported-sensor.eye
            dot=(expected@observed)/(np.linalg.norm(expected,axis=-1)*np.linalg.norm(observed))
            errors.append(np.degrees(np.arccos(np.clip(dot,-1,1))))
        residual=np.median(errors,axis=0)
        count=np.where(residual>params['threshold_deg'],count+1,0)
        if t>=onset:
            assert abs(residual[0,0]-row['angle_deg'])<1.e-6
            times=np.where((count>=params['consecutive'])&~np.isfinite(times),t-onset,times)
    assert np.isinf(times[:,0]).all()
    assert abs(times[18,40]-summary['cases']['step']['first_delay_s'])<1.e-5
    report={'target':target,'threshold_deg':params['threshold_deg'],'offsets_m':ranges.tolist(),
            'bearing_deg_clockwise_from_north':headings.tolist(),'clip_duration_from_onset_s':last-onset,
            'first_alert_s':[[round(x,5) if np.isfinite(x) else None for x in line] for line in times]}
    def minimum(horizon):
        return [int(ranges[detected][0]) if detected.any() else None for detected in times<=horizon]
    report.update(min_offset_for_alert_by_half_s_m=minimum(.500001),
                  min_offset_for_alert_in_clip_m=minimum(last-onset+.00001))
    save_json(folder/'sensitivity.json',report)
    print('Scored',times.size,'combinations of bearing and magnitude. Grid extremes in metres')
    for key in ('min_offset_for_alert_by_half_s_m','min_offset_for_alert_in_clip_m'):
        valid=[x for x in report[key] if x is not None]
        print(key,min(valid),max(valid),'unsupported bearings',len(headings)-len(valid))
    return report
def plot(report):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.colors import ListedColormap
    data=np.asarray(report['first_alert_s'],float)
    fig,ax=plt.subplots(figsize=(11,5.4))
    fig.subplots_adjust(left=.09,right=.86,top=.76,bottom=.2)
    colors=plt.cm.viridis_r.copy()
    colors.set_bad('#eaedf1')
    handle=ax.imshow(data.T,extent=[-2.5,357.5,60.5,-.5],cmap=colors,aspect='auto',interpolation='nearest',vmin=0,vmax=2.5)
    ax.set_xticks(np.arange(0,360,45),['N','NE','E','SE','S','SW','W','NW'])
    ax.set_ylabel('Horizontal offset (m)')
    ax.set_xlabel('Bearing of synthetic offset relative to true north',labelpad=10)
    ax.invert_yaxis()
    for spine in ax.spines.values():spine.set_visible(False)
    bar=fig.colorbar(handle,cax=fig.add_axes([.88,.2,.016,.56]))
    bar.set_label('First alert (s)')
    bar.outline.set_visible(False)
    fig.text(.09,.905,'Effect of offset direction on detection delay',fontsize=18,weight='bold',color='#172839')
    fig.text(.09,.827,'A320neo departure    /    5° bearing steps    /    1 m offset steps    /    three consecutive residuals over 1.5°',fontsize=11)
    fig.text(.09,.038,'Grey marks cases with no alert in 2.42 s. All cases reuse one set of optical tracks and the same viewing geometry.',fontsize=10)
    fig.savefig(ROOT/'Results/Sensitivity.png',dpi=130)
    plt.close(fig)
if __name__=='__main__':plot(scan())
