"""Check public deadline totals and matched transitions without the private inputs."""
import csv
from math import isfinite
from pathlib import Path

PATH=Path(__file__).resolve().parents[1]/'docs'/'metrics'/'queue_deadlines.csv'
POLICIES=('exact','wait50','wait100','project0','project50','project100')
GROUPS=(('bundled','all'),('guarded','all'),('guarded','replayed'),('guarded','backlog'))


def check(path=PATH):
    expected={(arm,subset,queue,mode) for arm,subset in GROUPS
              for queue in ('fifo','latest','reclocked') for mode in POLICIES}
    records={}
    with path.open(newline='') as f:
        for row in csv.DictReader(f,strict=True):
            key=tuple(row.pop(k) for k in ['profile','subset','queue','policy'])
            if key in records or key not in expected:
                raise ValueError('unexpected or duplicate group')
            measures={'along_mae_m','speed_mae_mps','vertical_mae_m','source_age_ms_mean',
                      'lag_ms_p95','lag_ms_max'}
            r={k:float(v) if k in measures and v else None if k in measures else int(v)
               for k,v in row.items()}
            if any(v is not None and (not isfinite(v) or v<0) for v in r.values()):
                raise ValueError('invalid count or measurement')
            records[key]=r
    if set(records)!=expected:
        raise ValueError('incomplete paired results')
    for (arm,subset,queue,mode),r in records.items():
        base=records[arm,subset,'fifo',mode]
        exact=records[arm,subset,queue,'exact']
        latest=records[arm,subset,'latest',mode]
        coverage=sum(r[k] for k in ('positions','unsupported','late','no_fix','unprocessed'))
        repeat=sum(r[k] for k in ('usable','missing','unsupported_draws'))
        known=sum(r[k] for k in ('control_inside','control_unresolved','false_direction'))
        if not (0<r['takes']==base['takes']==exact['takes']
                and coverage==r['queries']==131*r['takes']
                and repeat==r['draws']==256*r['takes']
                and known==r['usable']>=max(r['plus40_correct'],r['minus40_correct'])
                and r['positions']-base['positions']==r['gains']-r['losses']
                and r['plus40_correct']-base['plus40_correct']==r['plus40_gains']-r['plus40_losses']
                and r['predicted']<=r['positions'] and r['outside20']<=r['positions']
                and r['frames']==base['frames'] and r['over100']+r['discarded']<=r['frames']
                and (queue!='reclocked' or (r['discarded']==latest['discarded'] and
                     (mode!='exact' or all(r[k]==latest[k] for k in
                         ('positions','along_mae_m','usable','minus40_correct','plus40_correct')))))
                and r['lag_ms_p95']<=r['lag_ms_max']
                and all(r[k]==exact[k] for k in ('frames','discarded','over100','lag_ms_p95','lag_ms_max'))
                and (queue!='fifo' or not any(r[k] for k in
                     ('discarded','gains','losses','plus40_gains','plus40_losses')))
                and (mode.startswith('project') or not r['predicted'])
                and (mode!='exact' or not r['late'])
                and (r['positions']>0)==(r['along_mae_m'] is not None)):
            raise ValueError('inconsistent group '+str((arm,subset,queue,mode)))
    return len(records)


if __name__=='__main__':
    print('Verified',check(),'deadline summaries')
