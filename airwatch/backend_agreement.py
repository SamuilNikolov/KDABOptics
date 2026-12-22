"""Compare paced detector backends at fixed resolution, policy and camera times."""
import argparse
from itertools import groupby
import numpy as np

from .decision_timeline import rows
from .paced_report import load_run
from .score import table
from .weather_data import ROOT


def compatible(a,b):
    if a['backend']==b['backend']:
        raise ValueError('use distinct detector backends')
    for k in ('hashes','edge','threads','bridge_gaps','retry_gap','sustain','motion_scale'):
        if a.get(k,False)!=b.get(k,False):
            raise ValueError('incompatible '+k)


def events(left,right):
    """A skipped input may affect the rest of that clip through causal state."""
    if not left or left.keys()!=right.keys():
        raise ValueError('unmatched trials')
    for key in sorted(left):
        actor,phase,coat,pattern = key
        prefix = True
        for a,b in zip(left[key],right[key],strict=True):
            if (a['frame'],a['scene_s'])!=(b['frame'],b['scene_s']):
                raise ValueError('unmatched exposure')
            if (a['status']=='injected')!=(b['status']=='injected'):
                raise ValueError('unmatched injection')
            prefix = prefix and a['status']==b['status']
            common = a['status']==b['status']=='processed'
            located = 'angle_deg' in a and 'angle_deg' in b
            changed = a['prediction']!=b['prediction']
            action = 'same'
            if a['status']!=b['status']:
                action = 'input'
            elif common and changed:
                if a['prediction'] and b['prediction']:
                    action = 'switch'
                else:
                    action = 'gained' if b['prediction'] else 'lost'
            elif common and a['decision']!=b['decision']:
                action = 'localization'
            def on_time(r):
                return r['decision']=='correct' and not r['late']
            yield dict(actor=actor,phase=phase,coat=coat,pattern=pattern,frame=a['frame'],
                       common=common,equal_history=prefix,action=action,
                       base=a['decision'],other=b['decision'],base_label=a['prediction'],
                       other_label=b['prediction'],base_late=a.get('late'),other_late=b.get('late'),
                       base_timely=on_time(a),other_timely=on_time(b),
                       base_track=a.get('track'),other_track=b.get('track'),
                       angle_error_delta=abs(a['angle_deg']-b['angle_deg']) if located else None)


def counts(samples):
    shared = [r for r in samples if r['common']]
    same = [r for r in shared if r['equal_history']]
    errs = [r['angle_error_delta'] for r in same if r['angle_error_delta'] is not None]
    gains = sum(r['other_timely'] and not r['base_timely'] for r in samples)
    losses = sum(r['base_timely'] and not r['other_timely'] for r in samples)
    cause = {key:sum(r['action']==key for r in same) for key in ('gained','lost','switch','localization')}
    return dict(scheduled=len(samples),input_changes=sum(r['action']=='input' for r in samples),
                common=len(shared),matched_history=len(same),**cause,
                changed_after_input_difference=sum(not r['equal_history'] and r['action']!='same' for r in shared),
                both_answered=sum(bool(r['base_label'] and r['other_label']) for r in same),
                both_located=len(errs),error_delta_deg95=round(float(np.percentile(errs,95)),9) if errs else None,
                error_delta_deg_max=round(max(errs),9) if errs else None,
                on_time_gains=gains,on_time_losses=losses,
                deadline_only_gains=sum(r['base']==r['other']=='correct' and r['base_late'] and not r['other_late']
                                        for r in shared),
                deadline_only_losses=sum(r['base']==r['other']=='correct' and r['other_late'] and not r['base_late']
                                         for r in shared))


def evidence(folder,base):
    """Attach independent direct-replay margins only after verifying the full steady trajectory."""
    index = {}
    for r in rows(folder,'frames.csv'):
        key = r['actor'],r['phase'],r['coat'],'steady'
        if key not in base:
            continue
        i = int(r['frame'])
        if (key,i) in index or not 0<=i<len(base[key]):
            raise ValueError('duplicated or out-of-range auxiliary frame')
        a = base[key][i]
        if (a['frame']!=i or abs(float(r['tick'])-a['scene_s'])>1.1e-8
                or r['prediction']!=a['prediction'] or r['outcome']!=a['decision']
                or r['track']!=str(a.get('track',''))):
            raise ValueError('evidence does not reproduce baseline')
        index[key,i] = dict(direct_candidate=r['candidate'],direct_margin=r['margin'],
                            direct_retained=r['retained'],direct_reason=r['reason'])
    if len(index)!=sum(len(v) for k,v in base.items() if k[3]=='steady'):
        raise ValueError('missing steady evidence')
    return index


def report(baseline,variant,aux=None):
    a,left = baseline
    b,right = variant
    compatible(a,b)
    data = list(events(left,right))
    meta = dict(baseline=a['name'],variant=b['name'],backend=a['backend'],alternative=b['backend'])
    summary = [dict(meta,pattern='all',**counts(data))]
    for pattern,group in groupby(sorted(data,key=lambda r:r['pattern']),key=lambda r:r['pattern']):
        summary.append(dict(meta,pattern=pattern,**counts(list(group))))
    diff = []
    for r in data:
        if r['action']=='same' and r['base_timely']==r['other_timely']:
            continue
        key = r['actor'],r['phase'],r['coat'],r['pattern']
        if aux is not None and key[3]=='steady':
            r.update(aux[key,r['frame']])
        diff.append(r)
    return summary,diff


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('name')
    p.add_argument('base')
    p.add_argument('other')
    p.add_argument('--evidence',help='optional paint_limits report for the steady baseline')
    a = p.parse_args()
    if not all(n.isidentifier() for n in [a.name,a.base,a.other,a.evidence or a.base]):
        p.error('use local result names')
    ref = {}
    first = load_run(ROOT/a.base,ref)
    second = load_run(ROOT/a.other,ref)
    aux = evidence(ROOT/a.evidence,first[1]) if a.evidence else None
    summary,diff = report(first,second,aux)
    out = ROOT/a.name
    out.mkdir(exist_ok=False)
    table(out/'summary.csv',summary)
    table(out/'differences.csv',diff)
    for r in summary:
        print(r['pattern'],r['matched_history'],'paired deliveries',r['gained'],'gained',
              r['lost'],'lost',r['switch'],'type switches',r['input_changes'],'different drops')


if __name__=='__main__':
    main()
