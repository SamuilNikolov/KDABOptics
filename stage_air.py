"""Prepare atmosphere shader for a build between serialized UE sessions."""
from pathlib import Path
import sys
from session_guard import claim
root=Path(__file__).resolve().parent
def update(src):
    edits=[
    ('    [branch] if(Precip.x>0) light=lerp(light,.225*ambient,.34*Hydrometeors(ray,rangeM,Precip.x,false));',
     '    [branch] if(ParticleMS>0.) {\n'
     '        [branch] if(Precip.x>0.) light=RainExposure(light,ray,rangeM,ambient,Precip.x,false);\n'
     '        [branch] if(Precip.y>0.) light=RainExposure(light,ray,rangeM,ambient,Precip.y,true);\n'
     '        return light;\n'
     '    }\n'
     '    [branch] if(Precip.x>0) light=lerp(light,.225*ambient,.34*Hydrometeors(ray,rangeM,Precip.x,false));'),
    ('    return (mobile.a>0 && mobile.a<fixedSample.a) ? mobile.rgb : fixedSample.rgb;',
     '    if(mobile.a>0 && mobile.a<fixedSample.a) return mobile.rgb;\n'
     '    [branch] if(CloudOffset.w>0.) return DriftingSky(fixedSample,ray);\n'
     '    return fixedSample.rgb;'),
    ('float3 LayeredColour(float3 ray)\n{', 'float3 LayeredColour(float3 ray)\n{\n    [branch] if(EyeDeltaCM.w>0.) return FleetParallax(ray);'),
    ('// Advect a shared world-space distribution.', '#include "/Project/RunwayAir.ush"\n\n// Advect a shared world-space distribution.'),
    ('        if(depth>0) rangeM=min(rangeM,depth*.01);',
     '        [branch] if(AirModel.x>0 && !(movingDepth>0 && movingDepth<depth))\n'
     '            light=WetSurface(light,ray,depth*.01);\n'
     '        [branch] if(AirModel.w>0.) {\n'
     '            float limitM=min(depth>0?depth*.01:10000.,movingDepth>0?movingDepth*.01:10000.);\n'
     '            light=ResolveStrands(light,ray,theta,r,limitM);\n'
     '        }\n'
     '        if(depth>0) rangeM=min(rangeM,depth*.01);'),
    ('    float3 radiance=0;\n    [branch] if(PixelGrid==1) radiance=PixelRay(xy,rim);',
     '    float3 radiance=0;\n    float2 refracted=RunwayRefraction(xy);\n'
     '    [branch] if(PixelGrid==1) radiance=PixelRay(refracted,rim);'),
    ('radiance+=PixelRay(xy+delta,rim);','radiance+=PixelRay(refracted+delta,rim);'),
    ('if(Precip.x+Precip.y>0 || CasterCount>0) radiance=WeatherRay(radiance,xy,rim);',
     'if(Precip.x+Precip.y>0 || CasterCount>0 || AirModel.x+AirModel.w>0.) radiance=WeatherRay(radiance,refracted,rim);')]
    if 'RunwayAir.ush' in src:
        core=src.replace('#include "/Project/AircraftLights.ush"\n','')
        core=core.replace('AirModel.x+AirModel.w+SupportDiameter>0.', 'AirModel.x+AirModel.w>0.')
        assert all(new in core for _,new in edits)
        return src
    for old,new in edits:
        if src.count(old)!=1:raise ValueError(old)
        src=src.replace(old,new)
    return src
def main():
    active=root/'Sim/Shaders/Fisheye.usf'
    source=b'\n'.join((root/'ShaderLab'/file).read_bytes() for file in ('RunwayAir.ush','SpanHeight.ush','CableCoverage.ush','Parallax.ush'))
    new=update(active.read_text('utf8'))
    assert update(new)==new
    if '--apply' in sys.argv:
        with claim():
            target=active.with_name('RunwayAir.ush')
            if target.exists() and source!=target.read_bytes():raise ValueError('Shader already exists with different content')
            if not target.exists():target.write_bytes(source)
            if active.read_text('utf8')!=new:
                temp=active.with_suffix('.pending')
                temp.write_text(new,encoding='utf8',newline='\n')
                temp.replace(active)
        print('Air shader installed for next build')
    else:print('Validated hooks, no active shader edits')
if __name__=='__main__':main()
