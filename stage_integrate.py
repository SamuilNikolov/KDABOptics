"""Resolve grazing silhouettes across a pixel of the direct sensor. Stage only when idle."""
from pathlib import Path
from session_guard import claim
import stage_fringe
folder=stage_fringe.src.parents[2]/'Shaders'
anchor='            light=SunShadow(light,ray,depth*.01);'
code="""        {
#if OPTICS_DIRECT
            // At the rooftop a single detector row can cross over ten metres
            // of runway. Integrate seven subrows using the measured depth of
            // the visible surface. Keep foreground and occlusion tests intact.
            [branch] if(SolarMode==2u && ray.z<-.002 && ray.z>-.08 && depth>15000. && depth<450000.) {
                float3 result=0.;
                float2 slope=(uv-.5)*(2.*DirectTan);
                [loop] for(int s=-3;s<=3;s++) {
                    float2 offset=float2(0.,float(s)/(7.*Lens.w));
                    float2 sampleUV=uv+offset*(.5/DirectTan);
                    float3 dir=normalize(FrontAxis+(slope.x+offset.x)*RightAxis-(slope.y+offset.y)*UpAxis);
                    float sampleDepth=DirectLight.SampleLevel(SceneCubeSampler,sampleUV,0).a/max(.1,dot(dir,FrontAxis));
                    // Reject interpolation at strong depth discontinuities,
                    // including trees, walls and the apparent horizon.
                    float maxDelta=clamp(.95/(Lens.w*abs(ray.z)),.004,.032);
                    if(abs(sampleDepth-depth)>maxDelta*depth) sampleDepth=depth;
                    result+=SunShadow(light,dir,sampleDepth*.01);
                }
                light=result*(1./7.);
            } else
#endif
            light=SunShadow(light,ray,depth*.01);
        }"""
def shader():
    path=folder/'Fisheye.usf'
    text=path.read_text()
    if code in text:return
    assert text.count(anchor)==1
    path.write_text(text.replace(anchor,code))
def sources(directory):
    edits=[
        ('OpticsFeed.h','    bool SolarAirframe=false;',
         '''    bool SolarAirframe=false;
    bool IntegrateSun=false;
    uint32 ShadowModeFor(int32 Index) const {
        return SolarAirframe ? (IntegrateSun && DirectView(Index) ? 2u : 1u) : 0u;
    }'''),
        ('OpticsDisplay.cpp','    SurfaceWetness=FMath::Clamp(SurfaceWetness,-1.f,1.f);',
         '''    IntegrateSun=FParse::Param(Args,TEXT("OpticsIntegratedSun"));
    SurfaceWetness=FMath::Clamp(SurfaceWetness,-1.f,1.f);'''),
        ('OpticsDisplay.cpp','ViewData.SolarMode=SolarAirframe ? 1u : 0u;','ViewData.SolarMode=ShadowModeFor(J);'),
        ('CircuitReplay.cpp','        C->SetBoolField(TEXT("direct"),DirectView(I));',
         '''        C->SetBoolField(TEXT("direct"),DirectView(I));
        C->SetNumberField(TEXT("solar_mode"),ShadowModeFor(I));''')]
    pending={}
    for name,old,new in edits:
        path=directory/name
        text=pending.get(path,path.read_text())
        if new in text:continue
        assert text.count(old)==1,(name,old)
        pending[path]=text.replace(old,new)
    for path,text in pending.items():path.write_text(text)
def stage():
    stage_fringe.stage()
    shader()
    sources(stage_fringe.src.parent)
if __name__=='__main__':
    import sys
    if '--test' in sys.argv:
        import tempfile,shutil
        stage_fringe.stage(True)
        with tempfile.TemporaryDirectory() as work:
            target=Path(work)
            for name in ('OpticsFeed.h','OpticsDisplay.cpp','CircuitReplay.cpp'):
                shutil.copyfile(stage_fringe.src.parent/name,target/name)
            sources(target)
            sources(target)
    else:
        with claim():stage()
