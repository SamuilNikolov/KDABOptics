"""Diagnose sampling sensitivity before and after the existing classifier without retraining."""
from study_images import *
from learn import visible,assign
from proposals import Classifier,Patches
from collections import Counter

def process(name,cnn):
    study='pixel_'+name
    _,_,folder=locations(study)
    labels=read_json(folder/'support.json')
    exports=read_json(folder/'image_tracks.json')
    finder=Patches()
    records={}
    for (meta,path),truth,item in zip(frames(study),labels,exports,strict=True):
        im,crc=image(path)
        proposals,crops=finder(im)
        scores=cnn(crops)
        keep=[i for i,v in enumerate(scores) if v>=.5]
        assert item['i']==truth['frame']==meta['frame'] and crc==truth['png_crc32']==item['crc']
        assert [proposals[k]['center'] for k in keep]==[p['center'] for p in item['proposals']]
        if item['i']<7:continue
        targets=visible(truth)
        raw=assign(targets,proposals)
        filtered=assign(targets,item['proposals'])
        for j,t in enumerate(targets):
            status='matched' if j in filtered else ('filtered_or_reassigned' if j in raw else 'no_proposal_match')
            records[item['i'],t['id'],t['camera']]=dict(status=status,changed=t['changed_px'],peak=t['peak'],
                best_assigned_score=scores[raw[j]] if j in raw else None)
    return records

if __name__=='__main__':
    model=Classifier()
    a,b=[process(n,model) for n in ('point','quad')]
    regressions=[]
    summary={}
    for name in sorted({k[1] for k in a}|{k[1] for k in b}):
        cohort=[k for k in a if k[1]==name]
        stats={}
        for title,source in [('single',a),('integrated',b)]:
            stats[title]=dict(Counter(source[k]['status'] if k in source else 'unsupported' for k in cohort))
        for k in cohort:
            if a[k]['status']=='matched' and (k not in b or b[k]['status']!='matched'):
                regressions.append(dict(frame=k[0],id=name,camera=k[2],single=a[k],integrated=b.get(k)))
        summary[name]=stats
    save_json('Results/Studies/sampling_sensitivity.json',dict(baseline_count=len(a),counts_on_single_ray_cohort=summary,
        regressions=regressions,additional_integrated_support=len(set(b)-set(a))))
    print(summary)
