"""Verify age, support and vote totals against the field and model benchmarks."""
from .check_resection import read


def check():
    rows=read('vote_persistence',['domain','profile','policy'])
    field=read('analysis_field',['method'])
    grid=read('model_pair_states',['schedule','grouping','value'])
    size=len(rows)
    policies=['instant','last300','last700','last1500','two300','four300','four700']
    for domain,profile in [('field','family'),('testbed','guarded'),('testbed','bundled')]:
        key=domain,profile
        raw=rows[*key,'instant']
        if domain=='field':
            for label,method in [('instant','raw_family_vote'),('archived','display_family')]:
                if any(rows[*key,label][k]!=field[method,][k] for k in ('frames','correct','wrong','withheld')):
                    raise ValueError('field baseline changed')
        else:
            ref=grid['grid','all','all']
            if (raw['frames']!=ref['scheduled'] or raw['visible']!=ref[profile+'_ok']
                    or raw['correct']!=ref[profile+'_own_correct']
                    or raw['wrong']+raw['correct']!=ref[profile+'_own_voted']):
                raise ValueError('optical baseline changed')
        for policy in policies+(['archived'] if domain=='field' else []):
            r=rows.pop((*key,policy))
            if not (r['visible']==raw['visible']<=r['frames']==raw['frames']
                    and r['frames']==sum(r[k] for k in ('correct','wrong','unaudited','withheld'))
                    and r['series_wrong']<=r['series']==(1 if domain=='field' else 29)
                    and r['longest_wrong_run']<=r['wrong']
                    and r['correct']==raw['correct']+r['extra_correct']-r['lost_correct']
                    and r['wrong']==raw['wrong']+r['extra_wrong']-r['removed_wrong']):
                raise ValueError('inconsistent evidence')
            if policy=='archived':
                if any(r[k] is not None for k in ('carried','carried_wrong','older_wrong','age_over300')):
                    raise ValueError('unknown timing claimed')
                continue
            if not (r['age_over300']<=r['carried']<=r['correct']+r['wrong']+r['unaudited']
                    and r['older_wrong']<=r['carried_wrong']==r['extra_wrong']
                    and r['older_wrong']<=r['age_over300']
                    and r['extra_correct']+r['extra_wrong']<=r['carried']):
                raise ValueError('carry accounting')
            if policy.endswith('300') and r['age_over300']:
                raise ValueError('late release')
            if policy.startswith('last') and (r['lost_correct'] or r['removed_wrong']):
                raise ValueError('last vote displaced current vote')
    if rows:
        raise ValueError('extra scenarios')
    return size


if __name__=='__main__':
    print(f'checked {check()} persistence groups')
