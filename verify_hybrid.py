"""Checks the actual saved inspection shots and simulator inputs. No recognition."""
from types import SimpleNamespace
from unittest.mock import patch
import argparse
import numpy as np
from PIL import Image
from hybrid_site import folder,base,signed,runways,read_json,save_json
from field_surface import start,forward,length
from site_survey import pose
import bridge,weather_studio as w,runway_views as rv

def check_commands():
    old=bridge.limits['fov']
    old_fields=w.subject_fields
    def check(kind,key,row):
        if kind=='poses':return bridge.validate_poses(row)
        return bridge.validate(kind,key,row)
    try:
        bridge.limits['fov']=(4,240)
        with patch.object(bridge.hub,'push',side_effect=check) as push:
            for subject,(_,angle) in rv.departures.items():
                w.subject_fields=(angle,24)
                args=SimpleNamespace(subject=subject,radius=.12,mast=6.)
                t=rv.setup_subject(args)
                assert t>0
                assert len(push.call_args_list[-2].args[2]['items'])==6
                assert push.call_args_list[-1].args[2]['seconds']==t
                for name in w.presets:
                    cmds=w.config(preset=name,hour=20.5)
                    assert [row['fov'] for k,i,row in cmds if k=='lens']==[angle,24,135,135,135,135]
                    w.submit(cmds)
            for xyz,h,p in [([-220,110,1675],0,-90),([1580,390,255],251,-14)]:
                assert len(bridge.validate_poses(pose(xyz,h,p,100)))==7
            # Exercise the real viewer's control loop with synthetic frames.
            # No GUI, socket writes, external services or key injection.
            opts=dict.fromkeys(w.fields)
            opts.update(subject='B739',panel=False,ideal=False,radius=.12,mast=6.,seconds=10,
                        preset='scattered',day='2026-06-21',hour=20.5,field=135,hybrid=True,warmup=10)
            w.subject_fields=(8,24)
            args=SimpleNamespace(**opts)
            data=dict(hybrid_ready=True,google_progress=100,settled=True,weather={'t':1e10},time_s=474.35,rate=0)
            f=SimpleNamespace(meta=data,bgr=np.zeros((1024,1536,3),dtype=np.uint8))
            sub=SimpleNamespace(read=lambda timeout:f)
            push.reset_mock()
            from contextlib import ExitStack
            with ExitStack() as patches:
                for key in ('namedWindow','resizeWindow','imshow','destroyAllWindows','getWindowProperty'):
                    patches.enter_context(patch.object(w.cv2,key,return_value=1))
                patches.enter_context(patch.object(w.cv2,'waitKey',side_effect=list(map(ord,'120rp fw[]q'))))
                w.interactive(sub,args)
            seeks=[call.args[2] for call in push.call_args_list if call.args[0]=='replay']
            assert len(seeks)==4 and seeks[0]['seconds']==seeks[2]['seconds']==seeks[1]['seconds']+3
            assert [s['rate'] for s in seeks]==[0,1,0,1]
            assert args.field==140 and args.preset=='overcast' and args.hour==20.5
    finally:
        bridge.limits['fov']=old
        w.subject_fields=old_fields

def verify():
    check_commands()
    axes={**runways,'16':(start,forward,length)}
    mins={}
    for name,(p,v,dist) in axes.items():
        points=p[:2]+np.linspace(0,dist,1+int(np.ceil(dist/5)))[:,None]*v[:2]
        mins[name]=float(signed(points).min())
    assert min(mins.values())>30,mins
    refs=[q['content']['uri'] for q in read_json(base/'Hybrid.json')['root']['children']]
    assert all((base/q).is_file() for q in refs)
    assert {'Hybrid/oak.glb','Hybrid/belt.glb'}<=set(refs)
    assert not {'canopy.glb','Hybrid/woodland.glb','groves.glb'}&set(refs)
    print('All subjects, weather packets, survey poses,',len(refs),'local layers and margins',mins,flush=True)
    return dict(min_centerline_clearance_m=mins,local_layers=len(refs),subjects=list(rv.departures),presets=list(w.presets))

def compare(name):
    metadata=verify()
    loc=folder/name
    ref=read_json(folder/'Local'/'Shots.json')
    shots=read_json(loc/'Shots.json')
    assert len(shots)==len(ref)==9
    assert set(q['subject'] for q in shots)==set(rv.departures)
    count=0
    for a,b in zip(ref,shots):
        for k in ['index','subject','seconds','field','after_liftoff']:assert a[k]==b[k]
        for k in ['enu','forward','right','up','ev','fov']:
            assert np.allclose(a['camera'][k],b['camera'][k],rtol=0,atol=1e-5)
        assert b['progress']>=99.99 and b['meshes']>0 and 'Google' in b['credits']
        assert b['camera']['direct']
        for slot in ['Detail','Context']+(['City','Wide','South','Campus'] if b['index']==0 else []):
            path=loc/f"{b['index']:02d}_{b['subject']}_{slot}.png"
            with Image.open(path) as im:
                arr=np.asarray(im)
                assert arr.shape[1]>=1080 and arr[:arr.shape[0]//2].std()>6
                count+=1
    metadata.update(shots=len(shots),renders=count,min_load_pct=min(q['progress'] for q in shots),
                    visible_mesh_components=[q['meshes'] for q in shots],reference='Local/Shots.json, same timestamps, cam0 poses, lens fields and EV')
    print('Verified',count,'images')
    save_json(loc/'Checks.json',metadata)

if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('folder',nargs='?')
    n=args.parse_args().folder
    if n:compare(n)
    else:verify()
