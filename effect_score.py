"""Tie detector associations to the measured target-induced changes in actual RGB."""
from target_effect import out,original,image,read_json,save_json,zlib,np,sys,hashlib
from fisheye_gallery import Plate,teal,ink,gold,pale,Image
from optics import axes,lens_from_record
from flight import Fleet
from airframe_pose import posed_hull,animation
from study_images import lens_image
from collections import Counter
import cv2

def reference_folder(name):
    if name.startswith('mast_'):return original.parent/'Mast'/name[5:]
    if name.startswith('airport_'):return original.parent/'Airport'/name[8:]
    if name.startswith('physical_'):return original.parent/'Physical'/name[9:]
    return original/name

def load(name,j):
    root=out/name
    record=read_json(root/'run.json')['records'][j]
    original_rgb=image(reference_folder(name)/f'{j:02d}.png')[0]
    assert record['frozen']==zlib.crc32(original_rgb)
    views=[]
    with np.load(root/f'{j:02d}.npz') as archive:
        for k in ('initial','hidden','final'):
            view=original_rgb
            if record[k]['different']:
                view=original_rgb.copy()
                view.ravel()[archive[k+'_indices']]=archive[k+'_values']
            assert zlib.crc32(view)==record[k]['crc']
            views.append(view)
    return original_rgb,*views

def score(name):
    folder=out/name
    prior=reference_folder(name)
    run=read_json(folder/'run.json')
    assert hashlib.sha256((prior/'run.json').read_bytes()).hexdigest()==run['sha256']['reference']
    assert len(run['records'])==30
    fleet=Fleet()
    results=[];sums=Counter()
    for rec in run['records']:
        subject=rec['subject']
        j=rec['j']
        data=read_json(prior/f'{j:02d}.json')
        score=read_json(prior/f'{j:02d}.score.json')
        measured=score['nominal'][4]
        assert measured['n']==19 and measured['id']==subject
        used={q['camera']:q for q in measured['per_lens']}
        objects={(q['camera'],q['track']):q for q in data['rows'][19]['objects']}
        assert rec['t']==data['rows'][19]['t']
        state=fleet.at(rec['t'])[subject]
        info=fleet.info[subject]
        motion=animation(subject,info,rec['t']+info['offset'])
        hull=posed_hull(subject,motion['gear'],motion['shaft_deg'])@axes(*state[3:])+state[:3]
        rgb,initial,removed,restored=load(name,j)
        # Refuse to use difference maps if the repeat or restored pose no longer
        # matches the archived detector input, including sky and ground shadows.
        if not np.array_equal(rgb,initial) or not np.array_equal(rgb,restored):
            results.append(dict(j=j,subject=subject,verified=False))
            sums['failed_repeat']+=1
            continue
        sums['repeat_exact']+=1
        lenses=[]
        for c in range(6):
            camera=lens_from_record(data['calibration'],c)
            uv,inside=camera.project(hull)
            if not inside.any():
                assert c not in used,(name,j,c)
                continue
            if not inside.all():
                sums['partial_views']+=1
                continue
            delta=cv2.absdiff(lens_image(initial,c),lens_image(removed,c)).max(2)
            # Two pixels of allowance for interpolation, pixel integration and PSF.
            mask=np.zeros(delta.shape,'B')
            poly=cv2.convexHull(np.rint(uv*16).astype('i'))
            cv2.fillConvexPoly(mask,poly,1,shift=4)
            mask=cv2.dilate(mask,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(5,5)))
            signal=mask*delta
            edges=np.where(signal>=3)
            pixels={str(k):int(np.count_nonzero(signal>=k)) for k in [1,3,10,25]}
            center=(uv.min(0)+uv.max(0))/2
            item=dict(camera=c,center=center.tolist(),peak=int(signal.max()),pixels=pixels,
                      size=float(np.ptp(uv,axis=0).max()),locked=c in used)
            sums['full_views']+=1
            if not pixels['1']:sums['unchanged_views']+=1
            if c in used:
                obs=objects[c,used[c]['track']]
                assert obs['camera']==c
                x,y=used[c]['observed_px']
                distance=np.hypot(edges[1]-x,edges[0]-y)
                item['nearest_px']=float(distance.min()) if distance.size else None
                item['observed']=[x,y]
                item['route']=obs['route']
                left,top,right,bottom=obs['bbox']
                patch=signal[max(0,top-2):bottom+2,max(0,left-2):right+2]
                item['proposal_peak']=int(patch.max()) if patch.size else 0
                sums['locked_views']+=1
                if item['proposal_peak']>=3:sums['locked_with_effect']+=1
            lenses.append(item)
        assert lenses
        verified=measured['state']=='measured'
        if verified:sums['measured']+=1
        for threshold in (1,3,10,25):
            visible=sum(q['peak']>=threshold for q in lenses)
            supported=sum(q.get('proposal_peak',0)>=threshold for q in lenses)
            if visible>=2:sums[f'visible_{threshold}']+=1
            if verified and supported>=2:sums[f'measured_{threshold}']+=1
        results.append(dict(j=j,subject=subject,phase=rec['phase'],verified=True,
                    measured=verified,views=lenses,t=rec['t']))
    save_json(folder/'effect.json',dict(total=dict(sums),rows=results))
    print(name,dict(sums),flush=True)

def gallery(name):
    root=out/name
    report=read_json(root/'effect.json')
    p=Plate(1640,1374)
    p.head('Which pixels come from the aircraft?', 'Same exposure, flight time and six cameras. Only the specified aircraft moves out of view. Each original image must repeat exactly.')
    for x,heading in [(36,'Target'),(261,'Original'),(565,'Aircraft removed'),(869,'Difference × 5'),(1197,'Signal near the projected hull')]:
        p.word(x,134,heading,20,teal,True)
    choices=[0,3,6,9,15,21,27] if name.startswith(('mast_','airport_','physical_')) else [1,5,7,14,19,23,25]
    for n,j in enumerate(choices):
        top=187+151*n
        record=report['rows'][j]
        assert record['verified']
        k=sorted(record['views'],key=lambda v:(-v['locked'],-v['peak'],-v['size']))[0]
        c=k['camera']
        x,y=np.rint(k['center']).astype(int)
        data=load(name,j)
        im,hidden=[lens_image(frame,c) for frame in data[1:3]]
        effect=(np.minimum(cv2.absdiff(im,hidden).astype('i2')*5,255)).astype('B')
        p.word(34,top+14,record['subject'],22,ink,True)
        p.word(34,top+49,record['phase'].capitalize(),20)
        p.word(34,top+85,f'Cam {c}',17)
        for i,arr in enumerate([im,hidden,effect]):
            crop=Image.fromarray(arr[:,:,::-1]).crop((x-34,y-16,x+34,y+16))
            p.photo(crop,261+304*i,top,272,128,True)
        p.word(1197,top+11,f"Peak   {k['peak']} of 255",21,ink,True)
        p.word(1197,top+49,f"{k['pixels']['3']} pixels changed by ≥3",18)
        p.word(1197,top+85,'Track associated' if k['locked'] else 'No associated track',18,teal if k['locked'] else gold)
    p.word(34,1272,'Crops shown at 4×. Difference is absolute per color channel. The peak is the largest channel change within the hull plus two pixels.',18)
    p.word(34,1311,'The intervention includes shadows. Counts at one instant cannot establish identity or sustained visibility throughout the clip.',18)
    p.im.save(root/'Influence.png')
if __name__=='__main__':
    for key in sys.argv[1:]:
        score(key)
        if read_json(out/key/'effect.json')['total'].get('repeat_exact')==30:gallery(key)
