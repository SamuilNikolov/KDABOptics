"""Reconcile sampled outcomes against the distinct review of post-gap releases."""
from .check_anchor_comparison import ROOT, table


def check(root=ROOT):
    data=table(root/'relock_trial.csv',('scene','method','visibility'))
    reviews=table(root/'relock_review.csv',('subset',))
    if len(data)!=18 or len(reviews)!=5:
        raise ValueError('incomplete reports')
    for scene in ('natural','masked'):
        for method in ('direct','timeout','restart'):
            all_rows=data[scene,method,'all']
            if (all_rows['scheduled']!=259 or all_rows['checks']!=25 or
                    all_rows['masked']!=(15 if scene=='masked' else 0)
                    or all_rows['restarts']>all_rows['emitted']
                    or (method!='restart' and all_rows['restarts'])):
                raise ValueError('bad schedule')
            parts=[data[scene,method,k] for k in ('clear','partial')]
            for key,value in all_rows.items():
                if key in ('scheduled','masked','gap_withheld','emitted','restarts'):
                    if any(r[key]!=value for r in parts):
                        raise ValueError('inconsistent schedule')
                elif sum(r[key] for r in parts)!=value:
                    raise ValueError('bad subtotal')
            for tag in ('all','clear','partial'):
                r=data[scene,method,tag]
                direct=data[scene,'direct',tag]
                if (r['emitted']+r['masked']>r['scheduled'] or
                        r['emitted']+r['gap_withheld']!=direct['emitted']
                        or r['measured']+r['withheld']!=r['checks'] or r['checks']!=direct['checks']
                        or r['measured']!=r['within12']+r['wrong12']
                        or not r['within06']<=r['within12']<=r['within18']<=r['measured']<=direct['measured']
                        or r['wrong12']>direct['wrong12'] or r['within12']>direct['within12']):
                    raise ValueError('bad outcomes')
    base=data['natural','timeout','all']
    new=data['natural','restart','all']
    expected={'extra':new['emitted']-base['emitted'],'extra_sampled':new['measured']-base['measured'],
              'natural_starts':new['restarts'],
              'mask_only_starts':data['masked','restart','all']['restarts']-new['restarts'],
              'direct_flagged':data['natural','direct','all']['wrong12']}
    for tag,n in expected.items():
        r=reviews[tag,]
        if r['reviewed']!=n or r['both']+r['wrong']+r['uncertain']!=n:
            raise ValueError('bad review counts')
    return len(data)+len(reviews)


if __name__=='__main__':
    print('Checked',check(),'image comparisons')
