"""Paired daylight study. Proposals consume RGB only. Compare to plate support afterwards."""
from collections import Counter
from PIL import Image,ImageDraw
from study_images import *
from learn import assign,visible
from proposals import ImageTracker,Classifier

def paired():
    """Use a fixed denominator of lens/aircraft/time observations supported in reference."""
    result={}
    reference=set()
    for mode in ('reference','haze','late'):
        _,_,out=locations('sky_'+mode)
        rows=read_json(out/'support.json')
        entries=read_json(out/'image_tracks.json')
        support=set()
        matches=set()
        for row,entry in zip(rows,entries,strict=True):
            assert row['frame']==entry['i'] and row['png_crc32']==entry['crc']
            if entry['i']<7:continue
            expected=visible(row)
            pairs=assign(expected,entry['proposals'])
            for i,target in enumerate(expected):
                key=(entry['i'],target['id'],target['camera'])
                support.add(key)
                if i in pairs:matches.add(key)
        if mode=='reference':reference=support
        result[mode]={}
        for label in ['all']+sorted({x[1] for x in reference}):
            cohort={x for x in reference if label=='all' or x[1]==label}
            result[mode][label]=dict(reference_count=len(cohort),retained_support=len(cohort&support),
                matched_with_support=len(cohort&matches),lost_support=len(cohort-support))
    save_json('Results/Studies/daylight_paired.json',result)
    print({k:v['all'] for k,v in result.items()})

def compare():
    presets=read_json('Data/daylight.json')
    sheet=Image.new('RGB',(1512,800),'#0d1720')
    draw=ImageDraw.Draw(sheet)
    cnn=Classifier()
    summary={}
    truth=[]
    for j,mode in enumerate(presets):
        study='sky_'+mode
        job,folder,out=locations(study)
        data=read_json(job)
        assert data['weather']==presets[mode]
        tracker=ImageTracker(cnn)
        observations=[]
        for i,(meta,path) in enumerate(frames(study)):
            record=[meta[k] for k in ['aircraft','cameras','time_s','edge','cube']]
            if j==0:truth.append(record)
            else:assert truth[i]==record
            atlas,crc=image(path)
            observations.append(dict(i=i,crc=crc,proposals=tracker.step(atlas)))
        assert len(observations)==len(truth)
        save_json(out/'image_tracks.json',observations)
        support=inventory(study)
        panel=504*j
        tallies=Counter()
        for row,item in zip(support,observations,strict=True):
            i=item['i']
            assert item['crc']==row['png_crc32']
            if i<7:continue
            targets=visible(row)
            hits=item['proposals']
            pairs=assign(targets,hits)
            tallies.update(dict(frames=1,supported=len(targets),unmatched_proposals=len(hits)-len(pairs),matched=len(pairs),
                a320_supported=sum(x['id']=='A320neo' for x in targets),
                a320_matched=sum(targets[k]['id']=='A320neo' for k in pairs)))
            if i!=9:continue
            atlas,_=image(folder/f'{i:04d}.png')
            cam=lens_image(atlas,0)
            view=Image.fromarray(cam[:,:,::-1])
            crop=next(t for t in row['targets'] if t['camera']==0 and t['id']=='A320neo')
            x,y=np.rint(crop['center']).astype(int)
            sheet.paste(view.resize((500,500),Image.Resampling.LANCZOS),(panel,46))
            sheet.paste(view.crop((x-50,y-19,x+50,y+19)).resize((500,190),Image.Resampling.NEAREST),(panel,553))
            tallies.update({'cam0_peak_delta':crop['peak'],'cam0_changed_pixels':crop['changed_px']})
            draw.text((panel+18,18),f"{mode.upper()}    /    cam0     11.04 s     1024 px",fill='white')
            draw.text((panel+18,762),f"A320neo    5x    /    {crop['changed_px']} changed pixels     peak difference {crop['peak']}",fill='#cee3ec')
        summary[mode]=dict(tallies)
    save_json('Results/Studies/daylight.json',dict(metrics=summary,synchronized=True,
        caveat='Same virtual flyby. Weather changes the number of supported targets. Multiple lenses are not independent.'))
    sheet.save(ROOT/'Results/Daylight.png')
    print(summary)
if __name__=='__main__':
    import sys
    if '--paired-only' not in sys.argv:compare()
    paired()
