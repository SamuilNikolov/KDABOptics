"""Post-hoc validation of the image-only detector against projected mesh envelopes.

Geometric support is not the same as visibility. Occluded, subpixel, parked and partly
clipped objects are retained in the geometric inventory, never silently discarded.
"""
from optics import *
from airframe_pose import envelope
from sequence import frames
from scipy.optimize import linear_sum_assignment
from collections import defaultdict,Counter
from PIL import ImageFont
import zlib
def project_hull(lens,state,vertices):
    world=np.asarray(state['enu'])+vertices@axes(*state['heading_pitch_roll'])
    uv,inside=lens.project(world)
    if not np.any(inside):return None
    lo,hi=uv[inside].min(axis=0),uv[inside].max(axis=0)
    return dict(center=((lo+hi)*.5).tolist(),box=[*lo,*hi],size=float(max(hi-lo)),partial=bool(not inside.all()))
def compare(detections):
    hulls={k:np.array(q['hull']) for k,q in read_json('Data/gear.json').items()}
    summary=defaultdict(Counter)
    observations=[];pixel=[];angular=[];counts=Counter();ids=defaultdict(Counter)
    n=len(detections['frames'])
    selected=list(np.linspace(7,n-1,4).round().astype(int))
    review=Image.new('RGB',(4*360,3*175),(15,22,31))
    draw=ImageDraw.Draw(review)
    for (meta,path),row in zip(frames(),detections['frames'],strict=True):
        idx=meta['frame']
        assert idx==row['frame']
        if row['png_crc32']!=zlib.crc32(path.read_bytes()):
            raise ValueError('image changed since detection')
        if row['warmup']:continue
        if idx in selected:image=Image.open(path).convert('RGB')
        for i in range(6):
            lens=lens_from_record(meta,i)
            targets=[]
            for key,ac in meta['aircraft'].items():
                hit=project_hull(lens,ac,envelope(key,ac,hulls[key]))
                if hit:targets.append(dict(hit,id=key))
            obs=[q for q in row['objects'] if q['camera']==i]
            pairs={}
            if targets and obs:
                distance=np.linalg.norm(np.array([q['center'] for q in targets])[:,None]-np.array([q['center'] for q in obs])[None,:],axis=-1)
                gate=np.maximum(4.,.45*np.array([q['size'] for q in targets]))
                cost=distance/gate[:,None]
                cost[cost>1]=1e6
                for a,b in zip(*linear_sum_assignment(cost)):
                    if cost[a,b]<1e6:pairs[a]=int(b)
            counts.update(projected=len(targets),candidates=len(obs),paired=len(pairs),extra=len(obs)-len(pairs))
            for a,target in enumerate(targets):
                label=target['id']
                obj=obs[pairs[a]] if a in pairs else None
                summary[label]['projected']+=1
                category='partial' if target['partial'] else ('small' if target['size']<6 else 'resolved')
                summary[label][category]+=1
                record=dict(frame=idx,camera=i,truth=target,observed=obj)
                if obj:
                    p,q=np.array(target['center']),np.array(obj['center'])
                    rays,valid=lens.rays(np.stack([p,q]))
                    err=float(np.linalg.norm(p-q))
                    deg=float(np.degrees(np.arccos(np.clip(rays[0]@rays[1],-1,1))))
                    pixel.append(err);angular.append(deg)
                    record.update(pixel_error=err,angular_error_deg=deg)
                    summary[label]['paired']+=1
                    summary[label][category+'_paired']+=1
                    ids[f'{label}/cam{i}'][obj['track']]+=1
                observations.append(record)
                if idx in selected and (label,i) in [('A320neo',1),('C172P',0),('B739',0)]:
                    r={'A320neo':0,'C172P':1,'B739':2}[label]
                    x,y=np.rint(target['center']).astype(int);w,h=120,48
                    patch=image.crop((i*lens.w+x-w//2,y-h//2,i*lens.w+x+w//2,y+h//2))
                    px,py=360*selected.index(idx),175*r
                    review.paste(patch.resize((360,144),Image.Resampling.NEAREST),(px,py))
                    def box(coords,color):
                        x0,y0,x1,y1=coords
                        draw.rectangle((px+(x0-x+60)*3,py+(y0-y+24)*3,px+(x1-x+60)*3,py+(y1-y+24)*3),outline=color,width=2)
                    box(target['box'],'#efb340')
                    if obj:box(obj['bbox'],'#24e8ce')
                    draw.text((px+6,py+151),f"cam{i}   {idx:02}   {label}    "+(f"track {obj['track']}" if obj else 'unmatched'),fill='white')
            for b,det in enumerate(obs):
                if b not in pairs.values():observations.append(dict(frame=idx,camera=i,truth=None,observed=det))
    review.save(ROOT/'Results/Motion.png')
    stats=dict(counts=counts,by_aircraft=summary,track_hits=ids,
               pixel_p50_p95=np.percentile(pixel,[50,95]).tolist() if pixel else [],
               angular_deg_p50_p95=np.percentile(angular,[50,95]).tolist() if angular else [])
    save_json('Results/motion_scores.json',stats)
    save_json('Results/motion_pairs.json',observations)
    print(dict(counts),dict(summary),stats['angular_deg_p50_p95'])
    return stats
if __name__=='__main__':compare(read_json('Results/detections.json'))
