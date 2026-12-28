"""Verify that live timing, identity, motion and delivery counts agree."""
import csv
from pathlib import Path


def load_table(path):
    with path.open(encoding='utf8',newline='') as f:
        return list(csv.DictReader(f))


def verify_tables(folder,prefix):
    runs,groups,delivery=[load_table(folder/(prefix+name+'.csv')) for name in
                          ('live_audit','live_group_audit','live_delivery')]
    def key(r):
        return r['shot'],r['sky'],int(r['take'])
    index={key(r):r for r in runs}
    if len(runs)!=len(index) or set(index)!={key(r) for r in groups}:
        raise ValueError('missing or duplicate trial')
    for k,r in index.items():
        def n(label):
            return int(r[label])
        if (n('frames')+n('missing')!=480 or n('serial_gaps')>n('missing')
                or not 0<=n('late_100')<=n('late_33')<=n('frames')
                or not 0<=n('correct')<=n('labels')<=n('matched')<=n('frames')
                or not n('correct')<=n('near')<=n('matched')
                or not 0<=n('late_solutions')<=n('solved')<=131-n('unobserved_queries')
                or not 0<=n('wrong_queries')<=n('solved') or n('queries')!=131):
            raise ValueError('invalid live denominators')
        cohort=[g for g in groups if key(g)==k]
        locks=int(cohort[0]['locks'])
        if sorted(int(g['rank']) for g in cohort)!=(list(range(1,locks+1)) or [0]):
            raise ValueError('invalid group indices')
        for g in cohort:
            if (int(g['online'])!=int(r['group']=='True') or int(g['locks'])!=locks
                    or int(g['near'])+int(g['other'])>int(g['matched'])
                    or int(g['correct'])>min(int(g['near']),int(g['labels']))
                    or int(g['unsupported'])>int(g['solved'])):
                raise ValueError('invalid track counts')
    cases={(key(d),d['selection'],d['mode'],d['aged']):d for d in delivery}
    if len(delivery)!=len(cases) or len(delivery)!=16*len(runs):
        raise ValueError('invalid number of delivery cases')
    for k,r in index.items():
        for sel in ('single','fast'):
            for mode in ('wait','latest','project','hold100'):
                fresh,aged=[cases[k,sel,mode,s] for s in '01']
                if any(fresh[f]!=aged[f] for f in ('prior','solved','wrong_queries',
                       'sum_along_m','sum_up_m','sum_speed_mps','scored','wrong_trials')):
                    raise ValueError('age affected optical fit or report support')
                if mode=='wait' and sel=='single' and any(fresh[f]!=r[f] for f in
                        ('solved','wrong_queries','sum_along_m','sum_speed_mps')):
                    raise ValueError('unbounded wait changed exact exposure scores')
                for d in (fresh,aged):
                    valid=int(d['scored'])
                    clean=valid-int(d['wrong_trials'])
                    if (not 0<=int(d['prior'])<=int(d['solved'])<=131
                            or not 0<=int(d['false_controls'])<=valid<=int(d['trials'])==256
                            or not 0<=int(d['accurate_shifts'])<=int(d['positive'])+int(d['negative'])
                            or max(int(d['positive']),int(d['negative']))>clean):
                        raise ValueError('invalid 1 Hz counts')
    return set(index)


if __name__=='__main__':
    folder=Path(__file__).resolve().parents[1]/'docs/metrics'
    base=verify_tables(folder,'')
    extra=verify_tables(folder,'scale_')
    if base&extra or len(base)!=8 or len(extra)!=3:
        raise ValueError('incorrect capture manifest')
    print(len(base|extra),'simultaneous runs verified')
