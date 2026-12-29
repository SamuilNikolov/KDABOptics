"""Check change-point studies against the preceding missing-tag controls."""
from .check_epoch_witness import load,PROFILES,ROOT,MEANS

PATTERNS=('nominal','step500','change500','change1000','recovery','pulse','alternating')
TAGS=('fine','sparse','cut','edges','shared')
RULES=('tagged','reserve','one','split','prefer_tags','prefer_split')


def check(root=ROOT):
    old=load(root/'epoch_witness.csv')
    data=load(root/'age_break.csv',extra_means=('timing_mae_m',))
    if len(data)!=840:
        raise ValueError('bad study size')
    for p in PROFILES:
        for pat in PATTERNS:
            for tag in TAGS:
                for pop in ('all','both'):
                    paired={rule:data[p,pat,tag,rule,pop] for rule in RULES}
                    base=paired['reserve']
                    for rule,r in paired.items():
                        n=r['supported']
                        size=r['base']
                        key=(p,pat,tag,rule,pop)
                        if (r['scheduled']!=14080 or
                                size!=old[p,'nominal','fine','reserve',pop]['selected'] or
                                any(r[k]!=base[k] or r[k]>size for k in ('tagged_three','no_split'))
                                or n+r['short']+r['conflict']!=size
                                or r['timing_miss']>n or (rule=='tagged' and n!=r['tagged_three'])
                                or (rule in ('reserve','prefer_tags') and n!=size)
                                or (rule=='split' and r['conflict']!=r['no_split'])
                                or sum(r[k] for k in ('behind','ahead','inside','unresolved'))!=n):
                            raise ValueError('inconsistent support')
                        if any((r[k] is None)!=(n==0) for k in MEANS+('timing_mae_m',)):
                            raise ValueError('bad conditional metrics')
                        if n and (r['width_m']<=0 or abs(r['bias_m'])>r['mae_m']+1.e-6):
                            raise ValueError('invalid intervals')
                        if (tag!='shared' and r['timing_miss'] and
                                (rule in ('tagged','reserve','prefer_tags') or
                                 rule in ('split','prefer_split') and pat not in ('alternating','pulse'))):
                            raise ValueError('missed exact time within stated assumptions')
                        if key in old and any(r[k]!=old[key][k] for k in r.keys()&old[key].keys() if k!='base'):
                            raise ValueError('prior control changed')
                        if r['tagged_three']==size and rule in ('prefer_tags','prefer_split') and r!=paired['tagged']:
                            raise ValueError('changed tagged observation')
                        if r['tagged_three']==0 and rule=='prefer_tags' and r!=base:
                            raise ValueError('missing conservative fallback')
                        for sign in ('minus','plus'):
                            if (not r[sign+'15']<=r[sign+'25']<=r[sign+'40']<=n or
                                    r['wrong_'+sign+'40']>r['wrong_'+sign+'25'] or
                                    any(r[sign+s]+r['wrong_'+sign+s]>n for s in ('25','40'))):
                                raise ValueError('bad direction counts')
    return len(data)


if __name__=='__main__':
    print('Verified',check(),'age-change comparisons')
