"""Test transfer from the wrong view and shared coordinate errors on stored stereo pairs."""
import argparse
from collections import Counter,defaultdict
from copy import copy
from datetime import datetime,timezone
import json
from pathlib import Path
import zlib

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

from optics import Lens
from .camera_geometry_replay import perturb
from .moving_audit import px,replay,select_motion,selected,optics,coverage,table
from .pose_confounds import SHIFTS,counts,interval,histories,refit
from .reference_trials import projection
from .register_frame import FixedCenter
from .resection import solve
from .survey_gate import decide,verify
from .survey_trials import survey,restrict,fingerprint

CASES=('static','moving','neighbor','wrong_center','coordinate_bias','principal','label_bias')
RULES=('unchanged','background','survey','confirmed')


def sensor(lens):
    """A new fixed-center rotation and focal change, known only to image formation."""
    result=Lens(None,dict(lens.spec,focal_px=lens.f*.956))
    result.eye=lens.eye.copy()
    result.R=Rotation.from_rotvec(np.deg2rad([-.146,.047,-.132])).as_matrix()@lens.R
    return result


def projected(rows,H,size):
    """Map measured anchors and widths into the changed sensor. Preserve the audit copy."""
    if not rows:
        return []
    def points(r):
        x,y=r['center_px']
        h=r['width_px']/2
        return [r['anchor_px'],[x,y],[x-h,y],[x+h,y]]
    out=[]
    pts=np.asarray([points(r) for r in rows],float)
    mapped=cv2.perspectiveTransform(pts.reshape(1,-1,2),H).reshape(pts.shape)
    for r,(anchor,center,left,right) in zip(rows,mapped):
        if not (np.all(anchor>=0.) and np.all(anchor<size)):
            continue
        out.append(dict(r,anchor_px=anchor,center_px=center,width_px=float(np.linalg.norm(right-left)),
                        original=r))
    return out


def exposure(path,expected,shape):
    frame=min(path.glob('pair-*.jpg'),key=lambda p:abs(int(p.stem.split('-')[1])-expected))
    s=int(frame.stem.split('-')[1])
    image=cv2.imdecode(np.frombuffer(frame.read_bytes(),np.uint8),cv2.IMREAD_GRAYSCALE)
    h,w=shape
    if abs(expected-s)>2 or image is None or image.shape!=(h,w*2):
        raise ValueError('missing calibration exposure')
    return s,image[:,:w].copy(),image[:,w:].copy()


def audit_state(group,traces,original,fleet,start,actor):
    """Evaluate observed support back on the detector's original pixel grid."""
    proxy=copy(group)
    proxy.lenses=original
    proxy.tracks={}
    for k,obj in group.tracks.items():
        trial=copy(obj)
        trial.matches=[(s,left,right.get('original',right)) for s,left,right in obj.matches]
        proxy.tracks[k]=trial
    return selected(proxy,traces,fleet,start,actor)


def decisions(initial,template,target,fit,checks):
    proposal=solve(initial,*fit,move=True)
    revised=decide(initial,proposal.lens,checks)
    result=FixedCenter(initial,template).update(target)
    supported=result.lens is not None and verify(result.lens,*checks).ok
    return dict(unchanged=initial,background=result.lens,survey=revised.lens,
                confirmed=result.lens if supported else None)


def challenges(a,b,axis,template,other,image,changed,late,seed):
    for case in CASES:
        moving=case!='static'
        exposure_lens=late if moving else b
        fit,witness=survey(exposure_lens,seed,0.,0.)
        initial=b
        source=template
        if case=='neighbor':
            source=other
        if case in ('wrong_center','coordinate_bias'):
            initial=perturb(a,b,axis,'spacing_m',1.)[1]
        if case=='principal':
            initial=Lens(None,dict(b.spec,principal_px=(b.center+[6.,-4.]).tolist()))
            initial.eye,initial.R=b.eye,b.R
        if case=='coordinate_bias':
            offset=initial.eye-b.eye
            fit=(fit[0]+offset,*fit[1:])
            witness=(witness[0]+offset,witness[1])
        if case=='label_bias':
            fit=(fit[0],fit[1]+[5.,0.],fit[2])
            witness=(witness[0],witness[1]+[5.,0.])
        choices=decisions(initial,source,changed if moving else image,fit,witness)
        yield case,moving,choices


def study(path,stopped,settings=challenges):
    if not (path/'complete').is_file():
        raise ValueError('unfinished capture')
    data=json.loads((path/'live.json').read_text())
    original,traces=replay(data)
    shot=path.name.split('_')[0]
    if shot!=data['summary']['shot']:
        raise ValueError('mismatched scene')
    a,b=original.lenses
    _,other,template=exposure(path,90,(b.h,b.w))
    epoch,_,image=exposure(path,225,(b.h,b.w))
    if not 210<epoch<240:
        raise ValueError('expected a background check just before the second window')
    fleet,start,actor,point,_=px.reference(shot)
    axis=px.pair.basis()[0]
    def pos(t):
        return point(start+t)
    draws=px.pair.replay.randomize('acquisition_v1_'+actor,'evaluation')
    t,noise=draws[0],draws[4]
    age=histories(len(t))['jitter'][0]
    points=pos((t-age).ravel()).reshape(noise.shape)+noise
    ref=selected(original,traces,fleet,start,actor)
    ref_radio=interval(ref,points,axis,draws)
    late=sensor(b)
    transform=projection(late)@np.linalg.inv(projection(b))
    changed=cv2.warpPerspective(image,transform,(b.w,b.h))
    samples=[]
    for row in data['samples']:
        s=row['slot']
        left,right=row['views']
        if s>=epoch:
            right=projected(right,transform,[b.w,b.h])
        samples.append(dict(slot=s,views=[left,right]))
    seed=zlib.crc32(f'394/{path.name}'.encode())
    cache={}
    for case,moving,choices in settings(a,b,axis,template,other,image,changed,late,seed):
        for method,lens in choices.items():
            if stopped():
                raise InterruptedError('stopped')
            key=(moving,None if lens is None else fingerprint(lens))
            if key not in cache:
                if lens is None:
                    state=restrict(ref,True,False)
                else:
                    frames=dict(samples=samples) if moving else data
                    grp,log=refit(frames,(a,b),(a,lens),epoch)
                    if select_motion(log)!=select_motion(traces):
                        raise ValueError('a later camera changed the opening decision')
                    state=audit_state(grp,log,(a,b),fleet,start,actor)
                cache[key]=state,interval(state,points,axis,draws)
            state,r=cache[key]
            count,errors=optics(state,actor,pos,axis,ref)
            count['accepted']=int(lens is not None)
            # All scoring epochs before 8 s precede the check.
            early=restrict(state,True,False)
            earlier=optics(early,actor,pos,axis,ref)[0]
            count['late_supported']=count['supported']-earlier['supported']
            yield (case,method),(count,errors),r,ref_radio


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory',type=Path)
    p.add_argument('prefix',type=Path)
    p.add_argument('--until',type=datetime.fromisoformat)
    p.add_argument('--stop-dir',type=Path,action='append',default=[])
    args=p.parse_args()
    files=[args.prefix.with_name(args.prefix.name+'_'+kind+'.csv') for kind in ('optics','radio')]
    takes=sorted(args.directory.glob('*_*_*'))
    if (not takes or any(f.exists() for f in files)
            or (args.until is not None and args.until.tzinfo is None)):
        p.error('need valid input, a new prefix and UTC offset for any deadline')
    def stopped():
        return (any((d/'STOP').exists() for d in [args.directory,args.prefix.parent,*args.stop_dir])
                or (args.until is not None and datetime.now(timezone.utc)>=args.until))
    cv2.setNumThreads(1)
    eyes=defaultdict(list)
    radio=defaultdict(Counter)
    for i,path in enumerate(takes):
        for key,metrics,result,ref in study(path,stopped):
            eyes[key].append(metrics)
            for shift in SHIFTS:
                row=counts(result,shift,ref)
                row['takes_alerted']=int(row['ahead']+row['behind']>0)
                radio[(*key,shift)].update(row)
        print(i+1,'/',len(takes),flush=True)
    table(files[0],['case','method'],{k:coverage(v) for k,v in eyes.items()})
    table(files[1],['case','method','shift_m'],radio)


if __name__=='__main__':
    main()
