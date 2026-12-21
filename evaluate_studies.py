"""Compare three image-only proposal methods on a common set of synthetic clips."""
from collections import Counter,defaultdict
from time import perf_counter
from PIL import Image,ImageDraw
from study_images import *
from learn import TRAIN,HOLDOUT,assign,visible
from proposals import Classifier,Patches
from detect import Tracker,Motion

def compare(studies=('light','jets')):
    model=Classifier()
    methods=['motion','sensitive','cnn']
    stats=defaultdict(lambda:defaultdict(Counter))
    timings=defaultdict(list)
    reviews=[]
    for study in studies:
        _,folder,out=locations(study)
        truth=read_json(out/'support.json')
        records=[]
        for subject,span in segments(study):
            held=subject in HOLDOUT[study]
            group='held_out' if held else 'fit_clips'
            old=Motion()
            new=Patches()
            trackers={k:Tracker() for k in methods}
            idsets=defaultdict(Counter)
            for number,i in enumerate(span):
                atlas,crc=image(folder/f'{i:04d}.png')
                start=perf_counter()
                baseline=old(atlas)
                ready=perf_counter()
                hits,patches=new(atlas)
                split=perf_counter()
                scores=model(patches)
                selected=[dict(q,score=s) for q,s in zip(hits,scores,strict=True) if s>=.5]
                end=perf_counter()
                results=dict(motion=baseline,sensitive=hits,cnn=selected)
                for k in methods:trackers[k].step(i,results[k])
                row=truth[i]
                assert row['png_crc32']==crc
                records.append(dict(frame=i,warmup=number<7,clip=subject,png_crc32=crc,outputs=results))
                if number<7:continue
                timings['motion_ms'].append((ready-start)*1e3)
                timings['proposals_ms'].append((split-ready)*1e3)
                timings['cnn_ms'].append((end-split)*1e3)
                expected=visible(row)
                for key,found in results.items():
                    pairs=assign(expected,found)
                    match=[a for a,v in enumerate(expected) if v['id']==subject]
                    focus=[a for a in match if a in pairs]
                    count=dict(frames=1,projected_supported=len(expected),candidates=len(found),
                          paired=len(pairs),extra=len(found)-len(pairs),primary_expected=len(match),primary_paired=len(focus))
                    for g in [group,subject]:stats[g][key].update(count)
                    for a in focus:
                        h=found[pairs[a]]
                        idsets[key,h['camera']][h['track']]+=1
                    if key!='cnn' or number not in (7,12,17) or not match:continue
                    target=sorted(match,key=lambda a:expected[a]['changed_px'],reverse=True)[0]
                    q=expected[target]
                    obs=found[pairs[target]] if target in pairs else None
                    lens=lens_image(atlas,q['camera'])
                    x,y=np.rint(q['center']).astype(int)
                    crop=Image.fromarray(lens[:,:,::-1]).crop((x-52,y-22,x+52,y+22))
                    reviews.append((subject,number,q,obs,x,y,crop))
            for (key,cam),ids in idsets.items():
                for g in [group,subject]:stats[g][key].update(primary_tracks=len(ids),primary_dominant_hits=max(ids.values()))
        save_json(out/'proposals.json',records)
    for group,methods_out in stats.items():
        for key,r in methods_out.items():
            r['precision']=round(r['paired']/max(1,r['candidates']),4)
            r['recall']=round(r['paired']/max(1,r['projected_supported']),4)
            r['primary_recall']=round(r['primary_paired']/max(1,r['primary_expected']),4)
    result=dict(metrics=stats,median_p95_ms={k:np.percentile(v,[50,95]).tolist() for k,v in timings.items()},
                caveat='The clips share the same site and fleet. Unpaired detections may include genuine aircraft below the 3 pixel support threshold.')
    save_json('Results/Studies/comparison.json',result)
    print('held-out',dict(stats['held_out']),result['median_p95_ms'])
    for name in ('C172P','DA62','DA42','A320neo','B739'):
        print(name,[(key,stats[name][key]['primary_recall'],stats[name][key]['primary_tracks']) for key in methods])
    sheet=Image.new('RGB',(1260,5*207),(14,22,32))
    d=ImageDraw.Draw(sheet)
    for k,(subject,i,q,obs,x,y,crop) in enumerate(reviews):
        px,py=k%3*420,k//3*207
        sheet.paste(crop.resize((416,176),Image.Resampling.NEAREST),(px,py))
        def box(coords,color):
            x0,y0,x1,y1=coords
            d.rectangle((px+(x0-x+52)*4,py+(y0-y+22)*4,px+(x1-x+52)*4,py+(y1-y+22)*4),outline=color,width=2)
        box(q['support_box'],'#f7b241')
        if obs:box(obs['bbox'],'#52efce')
        d.text((px+9,py+182),f"{subject}    cam{q['camera']}    frame {i}    {q['changed_px']} px     "+(f"score {obs['score']:.2f}" if obs else 'unmatched'),fill='white')
    sheet.save(ROOT/'Results/Closest.png')
if __name__=='__main__':compare()
