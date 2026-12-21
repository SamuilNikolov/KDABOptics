"""Keep validation separate from the proposal generator. Use independent, bounded clip IDs."""
import cv2,zlib
from sitegeo import ROOT,read_json,save_json,np
from sequence import locations,frames
from optics import lens_from_record
from score_motion import project_hull
from airframe_pose import envelope

def image(path):
    encoded=np.fromfile(path,np.uint8)
    a=cv2.imdecode(encoded,cv2.IMREAD_COLOR)
    if a is None:raise ValueError(path)
    return a,zlib.crc32(encoded)
def lens_image(atlas,index):
    edge=atlas.shape[1]//3
    x,y=index%3*edge,index//3*edge
    return atlas[y:y+edge,x:x+edge]
def segments(study):
    path,folder,out=locations(study)
    job=read_json(path)
    clips=job.get('clips') or [dict(first=0,frames=len(job['times']),subject='all')]
    if [i for c in clips for i in range(c['first'],c['first']+c['frames'])]!=list(range(len(job['times']))):
        raise ValueError('clip boundaries')
    for clip in clips:
        yield clip['subject'],range(clip['first'],clip['first']+clip['frames'])

def inventory(study):
    _,folder,out=locations(study)
    plate,_=image(folder/'Background.png')
    hulls={key:np.asarray(info['hull']) for key,info in read_json('Data/gear.json').items()}
    records=[]
    for meta,path in frames(study):
        atlas,crc=image(path)
        objects=[]
        assert atlas.shape==plate.shape
        for i in range(6):
            lens=lens_from_record(meta,i)
            targets=[]
            for key,state in meta['aircraft'].items():
                projection=project_hull(lens,state,envelope(key,state,hulls[key]))
                if projection:
                    targets.append(dict(projection,id=key,camera=i,range_m=float(np.linalg.norm(lens.eye-state['enu']))))
            if not targets:continue
            rgb=lens_image(atlas,i)
            ref=lens_image(plate,i)
            for target in targets:
                p=np.asarray(target['box'])
                a,b=np.floor(p[:2]-1).astype(int).clip(0,lens.w-1)
                x,y=np.ceil(p[2:]+2).astype(int).clip(1,lens.w)
                near=[q for q in targets if q is not target and q['box'][0]<x and q['box'][2]>=a and q['box'][1]<y and q['box'][3]>=b]
                diff=cv2.absdiff(rgb[b:y,a:x],ref[b:y,a:x]).max(axis=2)
                v,u=np.nonzero(diff>=10)
                target.update(changed_px=len(v),peak=int(diff.max()),ambiguous=bool(near))
                if len(v):
                    target['centroid']=[float(u.mean()+a),float(v.mean()+b)]
                    target['support_box']=[int(u.min()+a),int(v.min()+b),int(u.max()+a+1),int(v.max()+b+1)]
                objects.append(target)
        records.append(dict(frame=meta['frame'],t=meta['time_s'],png_crc32=crc,targets=objects))
    save_json(out/'support.json',records)
    for name,span in segments(study):
        found=[q for i in span for q in records[i]['targets'] if (name=='all' or q['id']==name) and not q['partial']]
        print(name,'whole projections',len(found),'changed p10/50/90',np.percentile([v['changed_px'] for v in found],[10,50,90]) if found else [])
    return records
if __name__=='__main__':
    import sys
    for study in sys.argv[1:]:inventory(study)
