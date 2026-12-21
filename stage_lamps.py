"""Append project lamp shader only between benchmark queues."""
from stage_air import root,update
from session_guard import claim
import sys
hook='#include "/Project/AircraftLights.ush"'
def source():
    return '\n'.join((root/'ShaderLab'/s).read_text('utf8') for s in ('LightAnchors.ush','AircraftLights.ush',
                                                                       'SupportSites.ush','ThinSupports.ush'))
def inject(text):
    src=update(text)
    if 'float SensorShoulder;' not in src:
        assert src.count('float4 Develop(')==1 and src.count('return float4(rgb,1);')==1
        src=src.replace('float4 Develop(', 'float SensorShoulder;\nfloat4 Develop(')
        src=src.replace('return float4(rgb,1);','''[branch] if(SensorShoulder>0.) {
        // Alternative monotone output transform in linear light. Preserve black,
        // open the toe and roll toward display white without a hard white clip.
        float3 level=min(x,65504.);
        float3 response=level*(3.6*level+1.24)/(level*(3.6*level+1.60)+1.);
        rgb=lerp(rgb,response,SensorShoulder);
    }
    return float4(rgb,1);''')
    if hook in src:
        assert 'light+=AircraftLamps' in src and 'light=MastCoverage' in src
        return src
    for old,new in [
       ('#include "/Project/RunwayAir.ush"','#include "/Project/RunwayAir.ush"\n'+hook),
       ('if(CasterCount>0 && !(movingDepth','if(CasterCount>0 && SunVector.w>0. && SunVector.z>=.08 && !(movingDepth'),
       ('        if(depth>0) rangeM=min(rangeM,depth*.01);','''        if(depth>0) rangeM=min(rangeM,depth*.01);
        [branch] if(SupportDiameter>0.) {
            float farM=min(depth>0.?depth*.01:1.e5,movingDepth>0.?movingDepth*.01:1.e5);
            light=MastCoverage(light,ray,theta,farM);
        }
        [branch] if(LampClock>=0. && CasterCount>0) {
            light+=AircraftLamps(ray,theta,depth>0.?depth*.01:1.e5,movingDepth>0.?movingDepth*.01:1.e5);
        }''')]:
        assert src.count(old)==1,old
        src=src.replace(old,new)
    return src.replace('AirModel.x+AirModel.w>0.', 'AirModel.x+AirModel.w+SupportDiameter>0.')
if __name__=='__main__':
    p=root/'Sim/Shaders/Fisheye.usf'
    dest=p.with_name('AircraftLights.ush')
    result=inject(p.read_text('utf8'))
    assert inject(result)==result
    if '--apply' in sys.argv:
        with claim():
            if dest.exists() and dest.read_text('utf8')!=source():raise ValueError('check existing light shader')
            if not dest.exists():dest.write_text(source(),encoding='utf8',newline='\n')
            if p.read_text('utf8')!=result:
                trial=p.with_suffix('.new')
                trial.write_text(result,encoding='utf8',newline='\n')
                trial.replace(p)
        print('Installed aircraft lighting for next build')
    else:print('Validated lamp shader hooks, no installation')
