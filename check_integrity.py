"""Post-hoc regression checks. Only this stage uses projected truth for lock scoring."""
from sitegeo import read_json,save_json,np
from integrity import folder
from monitor import PersistentGate, Monitor

def verify():
    summary=read_json(folder/'summary.json')
    cases=summary['cases']
    rows=read_json(folder/'observations.json')
    nominal=read_json(folder/'nominal_observations.json')
    assert cases['nominal']['valid']==30 and cases['nominal']['active_frames']==0
    assert cases['lost_report']['state_counts']=={'no_report':30}
    assert cases['optical_gap']['state_counts']=={'measured':24,'insufficient_views':6}
    assert cases['radial']['active_frames']==0
    radial=max(abs(a['angle_deg']-b['angle_deg']) for a,b in zip(rows['nominal'],rows['radial'],strict=True))
    assert radial<1e-4
    assert cases['step']['first_delay_s']==.166667
    assert cases['optical_gap']['first_delay_s']==.75
    assert all(cases[k]['first_delay_s'] is not None for k in ('drift','rotating','diverging','delayed'))
    assert all(r['views']>=2 for r in rows['lost_report'] if r['t']>=summary['start_s'])
    # Missing observations and long time gaps must each clear a pending alarm.
    gate=PersistentGate()
    flags=[gate.update(dict(t=t,angle_deg=d)) for t,d in [(0,5),(.1,4),(.2,None),(.3,3),(.4,4),(.8,3),(.9,3),(1.,3)]]
    assert flags==[False]*7+[True]
    for t in [0.,-1.]:
        watch=Monitor([])
        watch.step(0.,[],[],{})
        try:watch.step(t,[],[],{})
        except ValueError:pass
        else:raise AssertionError('repeated time accepted')
    labels=read_json('Results/motion_pairs.json')
    associations={(x['frame'],x['camera'],x['observed']['track']):x['truth']['id'] if x['truth'] else None for x in labels if x['observed']}
    hits=[];false=[]
    for name,series in nominal.items():
        for row in series:
            if row['t']<summary['start_s']:continue
            for v in row['per_lens']:
                record=(row['frame'],v['camera'],v['track'])
                if associations[record]==name:hits.append(record)
                else:false.append([*record,name,associations[record]])
    result=dict(supported=len(hits),unsupported_or_confused=false,radial_difference_deg=radial,
                nominal_observable=sum(x['valid'] for x in summary['nominal_by_id'].values()),
                nominal_alarms=sum(x['active_frames'] for x in summary['nominal_by_id'].values()))
    save_json(folder/'checks.json',result)
    print('locks',len(summary['locks']),'supported',len(hits),'unsupported or confused',len(false),
          'measured nominal frames',result['nominal_observable'],'active alarms',result['nominal_alarms'])
if __name__=='__main__':verify()
