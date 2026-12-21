"""Dry exercise of the camera and weather command path. No packets or UE session."""
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import patch,MagicMock
import csv,math
import bridge,overnight,rooftop_trials as roof
from night_line import plans,OUT

def test():
    with (OUT/'Review/runway_arc.csv').open(encoding='utf-8-sig') as stream:
        framing={(r['actor'],r['kind']):r for r in csv.DictReader(stream)}
    sends={}
    def send(kind,key,obj):
        if kind=='poses':bridge.validate_poses(obj)
        else:bridge.validate(kind,key,obj)
        sends[kind,key]=obj
    def capture(a,sub,folder,duration,film):
        r=framing[a.subject,a.program]
        assert a.subject in folder.name and folder.name.endswith(a.program)
        assert duration==18 and a.mast==6
        poses=sends['poses','scene']['items']
        assert len(poses)==6
        replay=sends['replay','fleet']
        assert replay['rate']==1 and abs(replay['seconds']+9.45-float(r['center_s']))<.0001
        for i in range(a.active):
            p=poses[i]
            assert abs(math.hypot(p['forward'],p['right'])-.12)<.0001 and p['up']==4.5
            assert p['heading']==float(r['yaw']) and p['pitch']==float(r['pitch'])
            s=sends['format',f'cam{i}']
            assert s['fov']==float(r['primary' if i==0 else 'context'])
            assert s['projection']==1 and s['aspect']==16/9 and s['fit']==1
        sends.clear()
        return dict(delivery_fps=0)
    with ExitStack() as ctx:
        ctx.enter_context(patch.object(bridge.hub,'push',side_effect=send))
        ctx.enter_context(patch.dict(bridge.limits,fov=(4,240)))
        for attr in ['status','snap','save_json','check_frame','get_eye','credited','Film']:
            ctx.enter_context(patch.object(roof,attr))
        ctx.enter_context(patch.object(roof,'wait_ready',return_value=SimpleNamespace(meta={},bgr=None)))
        ctx.enter_context(patch.object(roof,'measure',side_effect=capture))
        ctx.enter_context(patch.object(roof.Path,'mkdir'))
        count=0
        for plan in ('runwayarc','runwayweather'):
            for tag,options in plans()[plan]:
                args=overnight.parse_trial([tag]+options.split())
                args.mast=6.;args.out=OUT/'dry';args.hybrid=True
                sub=MagicMock()
                roof.Film.reset_mock()
                roof.run(sub,args)
                n=1 if args.runway_actor else 5
                assert roof.Film.call_count==n
                assert not sub.mock_calls
                count+=n
        print(count,'dry camera sequences passed')
if __name__=='__main__':test()
