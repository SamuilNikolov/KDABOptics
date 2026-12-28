"""Reconcile the released mark-transfer experiments with the paced exposure study."""
import csv
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/'docs'/'metrics'


def check(root=ROOT):
    with (root/'paced_clocks.csv').open(newline='') as f:
        earlier={(r['mode'],r['clock'],int(r['shift_m'])):r for r in csv.DictReader(f,strict=True)
                 if r['policy']=='exact'}
    data={}
    with (root/'frame_witness.csv').open(newline='') as f:
        for row in csv.DictReader(f,strict=True):
            key=tuple(row.pop(k) for k in ('mode','scene','method'))
            if key in data:
                raise ValueError('duplicate comparison')
            data[key]={k:int(v) for k,v in row.items()}
    if len(data)!=105:
        raise ValueError('missing runs')
    for mode in ('fifo','latest','stride20'):
        for scene in ('nominal','completion','fixed600','step_dropout','index_dropout','joint_dropout','shared600'):
            for method in ('tag','hold','direct','index','agree'):
                r=data[mode,scene,method]
                n=r['usable']
                if not (min(r.values())>=0 and r['scheduled']==3072==n+r['early_short']+r['late_short']
                        and r['false_direction']+r['inside']+r['unresolved']==n
                        and n>=max(r[k] for k in ('plus40','minus40','used_hold','bad_time','reversed_direction'))
                        and r['disagreement']<=r['scheduled'] and (method=='agree' or r['disagreement']==0)
                        and (method not in ('tag','direct') or r['used_hold']==0)):
                    raise ValueError('unbalanced witness results')
                if scene=='nominal' and r['bad_time']:
                    raise ValueError('invalid nominal exposure bound')
                if method=='tag' and scene in ('nominal','completion'):
                    clock='exposure' if scene=='nominal' else 'completion'
                    ref=earlier[mode,clock,0]
                    if (n!=int(ref['usable']) or r['false_direction']!=int(ref['wrong_final'])
                            or r['inside']!=int(ref['final_target'])
                            or r['minus40']!=int(earlier[mode,clock,-40]['final_target'])
                            or r['plus40']!=int(earlier[mode,clock,40]['final_target'])):
                        raise ValueError('different histories from original processing experiment')
            if not (data[mode,scene,'direct']['usable']<=data[mode,scene,'agree']['usable']
                    <=data[mode,scene,'hold']['usable']==data[mode,scene,'index']['usable']
                    <=data[mode,scene,'tag']['usable']):
                raise ValueError('unexpected pulse availability')
    return len(data)


if __name__=='__main__':
    print('Verified',check(),'witness groups')
