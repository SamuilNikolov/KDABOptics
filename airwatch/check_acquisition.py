"""Check denominator integrity and paired trial invariants without raw footage."""
import csv
from itertools import product
from pathlib import Path


def check(path):
    with path.open(encoding='utf8',newline='') as f:
        data=list(csv.DictReader(f))
    shots=('trainer','roll42','crossing')
    skies=('three-decks','sunset')
    cases=('intact','late_a','late_both','loss','gap_b','restart_a')
    modes=('fixed','retry','buffer','moving')
    fields=('shot','sky','case','mode','aged')
    index={tuple(row[k] for k in fields):row for row in data}
    if len(data)!=len(index) or set(index)!=set(product(shots,skies,cases,modes,'01')):
        raise ValueError('missing or duplicate treatment')
    if len({(r['profile'],r['take']) for r in data})!=1:
        raise ValueError('changed detector or take')
    for key,r in index.items():
        shot,sky,case,mode,age=key
        end=int(r['lock_slot'] or 0)
        def n(field):
            return int(r[field])
        if end and (end not in range(60,181,15) or (mode=='fixed' and end!=60)):
            raise ValueError('invalid acquisition slot')
        if (not 0<=n('other_after_target')<=n('paired')-n('near')<=n('paired')<=480-end
                or not 0<=n('wrong_queries')<=n('solved')<=n('queries')==131
                or not 0<=n('wrong_trials')<=n('scored')<=n('trials')==256
                or not 0<=n('false_controls')<=n('scored')
                or not 0<=n('accurate_shifts')<=n('positive')+n('negative')
                or any(not 0<=n(k)<=n('scored')-n('wrong_trials') for k in ('positive','negative'))):
            raise ValueError('inconsistent denominators')
        if not end and (n('paired') or n('solved') or n('scored')):
            raise ValueError('result without a lock')
        if case in ('late_a','late_both') and mode=='fixed' and end:
            raise ValueError('insufficient opening support')
        if case=='restart_a' and n('scored'):
            raise ValueError('followed replacement identity')
        if mode=='buffer':
            retry=index[shot,sky,case,'retry',age]
            for k in ('lock_slot','paired','near','other_after_target'):
                if r[k]!=retry[k]:
                    raise ValueError('buffer altered the vote')
        if mode=='retry' and end==60:
            baseline=index[shot,sky,case,'fixed',age]
            if any(r[k]!=baseline[k] for k in r if k!='mode'):
                raise ValueError('initial vote changed')
        if age=='1':
            fresh=index[shot,sky,case,mode,'0']
            for k in ('lock_slot','paired','near','other_after_target','solved','wrong_queries',
                      'sum_along_m','sum_side_m','sum_up_m','sum_speed_mps','scored','wrong_trials'):
                if r[k]!=fresh[k]:
                    raise ValueError('report age affected optical fit or eligibility')
    with path.with_name('acquisition_age.csv').open(encoding='utf8',newline='') as f:
        sensitivity=list(csv.DictReader(f))
    observed={(r['shot'],r['sky'],r['aged'],r['mode']) for r in sensitivity}
    if len(observed)!=len(sensitivity) or observed!=set(product(
            shots,skies,'01',('point','unknown','either','ms050','ms200'))):
        raise ValueError('missing or duplicate age treatment')
    for r in sensitivity:
        main=index[r['shot'],r['sky'],'intact','moving',r['aged']]
        if any(r[k]!=main[k] for k in ('take','trials','scored')) or r['suspect']!=main['wrong_trials']:
            raise ValueError('changed track or report support')
        if sum(int(r[k]) for k in ('alerts','resolved_clear','unresolved'))!=int(r['scored']):
            raise ValueError('inconsistent decision partition')
        if r['mode']=='point' and (r['alerts']!=main['false_controls']
                or r['ahead_hits']!=main['positive'] or r['behind_hits']!=main['negative']
                or 2*int(r['all_within_10m'])!=int(main['accurate_shifts'])):
            raise ValueError('point comparison changed')
    return len(data)+len(sensitivity)


if __name__=='__main__':
    path=Path(__file__).resolve().parents[1]/'docs/metrics/acquisition.csv'
    print(check(path),'treatments verified')
