"""Check the ground stripe summaries against the previous real-frame baseline."""
import csv

if __package__:
    from .check_resection import read,ROOT
else:
    from check_resection import read,ROOT


def check():
    synthetic=read('stripe_trials',['case'])
    size=len(synthetic)
    cases=('clear','zoom','rain_streaks','glare','blocked','joint','shared','missing','lost','duplicate')
    for case in cases:
        r=synthetic.pop((case,))
        n=r['passes']
        if not (n==12 and r['start']==4011 and r['scheduled']==20*n
                and sum(r[k] for k in ('sparse','unstable','switch','fit','accepted'))==n
                and r['combined']<=min(r['accepted'],r['baseline'])<=n
                and 0<=r['initial_heights']<=r['baseline']*20
                and 0<=r['released']<=r['combined']*20
                and bool(r['combined'])==(r['time_ms_p50'] is not None)
                and bool(r['released'])==(r['error_m_p95'] is not None)):
            raise ValueError('invalid simulated stripe counts')
        if case in ('missing','lost','duplicate') and r['combined']:
            raise ValueError('unsupported anchor released')
    if synthetic:
        raise ValueError('unexpected extra conditions')
    with (ROOT/'surface_field.csv').open(newline='') as f:
        ref={(r['mode'],r['window']):r for r in csv.DictReader(f)
             if r['light']=='source' and r['tolerance_m']=='0.075'}
    with (ROOT/'stripe_field.csv').open(newline='') as f:
        for row in csv.DictReader(f):
            old=ref.pop((row['mode'],row['window']))
            if not (row['before']==old['status'] and row['baseline_heights']==old['released']
                    and row['approach']==old['frames'] and row['rollout']==old['rollout']
                    and 0<=int(row['stripe_approach'])<=int(old['approach_checks'])
                    and 0<=int(row['stripe_rollout'])<=int(old['ground_checks'])):
                raise ValueError('field reference drifted')
            if row['stripe']!='sparse' or int(row['stripe_approach'])>=8 or int(row['combined']) or int(row['released']):
                raise ValueError('unexpected release on sparse field evidence')
            size+=1
    if ref:
        raise ValueError('incomplete real recording checks')
    return size


if __name__=='__main__':
    print(f'checked {check()} stripe conditions')
