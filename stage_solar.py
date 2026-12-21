"""Prepare a tested opt-in lighting variant. Install only between UE sessions."""
from session_guard import claim
from pathlib import Path
from generate_shadow import generate
root=Path(__file__).resolve().parent
folder=root/'Sim/Shaders'

def stage():
    file=folder/'Fisheye.usf'
    old=file.read_text()
    inc=folder/'SolarAirframe.ush'
    src=root/inc.name
    assert src.read_text()==generate()
    if 'SolarAirframe.ush' in old:
        assert inc.read_bytes()==src.read_bytes()
        return
    assert not inc.exists() or inc.read_bytes()==src.read_bytes()
    anchor='float4 ShadowRight[5];'
    begin='        float3 offset=at-SunVector.xyz*(dot(up,at)/sunZ);'
    end='        float opacity=1.-smoothstep(-penumbra,penumbra,signedDist);'
    pen='        float penumbra=.10+.00465*travel+.32*distanceMetres/max(80.,Lens.w);'
    assert all(old.count(q)==1 for q in (anchor,begin,end,pen))
    code=old.replace(anchor,anchor+'\nuint SolarMode;\n#include "/Project/SolarAirframe.ush"')
    i,j=code.index(begin),code.index(end)
    legacy=code[i:j].replace(pen+'\n','').replace('float signedDist=','signedDist=')
    branch=pen+"""
        float signedDist;
        [branch] if(SolarMode>0u) {
            float3 sunLocal=float3(dot(fu,SunVector.xyz),dot(rt,SunVector.xyz),sunZ);
            float3 origin=float3(-dot(fu,toBody),-dot(rt,toBody),ShadowOrigin[i].w-dot(up,toBody));
            signedDist=SolarAirframe(len,sunLocal,origin);
        } else {
"""
    new=code[:i]+branch+''.join('    '+line for line in legacy.splitlines(True))+'        }\n'+code[j:]
    inc.write_bytes(src.read_bytes())
    file.write_text(new)
if __name__=='__main__':
    with claim():stage()
