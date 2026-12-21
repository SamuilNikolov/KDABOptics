"""Optional radiance sensitivity sweep around the existing daylight solar disk.
No replacement sun. No change to scene lights or cloud transport. Keep default gain 1.
"""
from pathlib import Path
import stage_fan,tempfile,shutil
from session_guard import claim
root=Path(__file__).resolve().parent/'Sim'
app='Source/KDABOptics/'
api='Source/OpticsImaging/Public/ProjectLens.h'
impl='Source/OpticsImaging/Private/ProjectLens.cpp'
shader='Shaders/Fisheye.usf'
response="""        // Estimated lost highlight energy, before the PSF and the film response.
        // Only the directly visible bright core participates. Respect depth for
        // buildings, aircraft and terrain. Require measured light in the sample
        // so an opaque cloud cannot turn into a synthetic luminous disk.
        [branch] if(DiskBoost>0. && SunVector.z>.02 && dot(ray,SunVector.xyz)>.999966 &&
                     (depth<=0. || depth>2.e6) && (movingDepth<=0. || movingDepth>2.e6)) {
            float lum=dot(light,float3(.2126,.7152,.0722));
            float chord=length(ray-SunVector.xyz);
            float core=1.-smoothstep(.0046,.008,chord);
            light*=1.+DiskBoost*core*smoothstep(19500.,51500.,lum);
        }
"""
edits=[
 (app+'OpticsFeed.h','    float VeilFraction=0.f;','\n    float DiskStops=0.f;'),
 (app+'OpticsDisplay.cpp','    VeilFraction=FMath::Clamp(VeilFraction,0.f,.025f);',
  '\n    FParse::Value(Args,TEXT("OpticsDiskEV="),DiskStops);\n    DiskStops=FMath::Clamp(DiskStops,0.f,8.f);'),
 (app+'OpticsDisplay.cpp','            ViewData.VeilFraction=VeilFraction;',
  '\n            if(DiskStops>0.f && Sun.IsValid()) {\n                ViewData.DiskBoost=FMath::Pow(2.f,DiskStops)-1.f;\n                ViewData.SunVector=FVector4f(FVector3f(-Sun->GetForwardVector()),0.f);\n            }'),
 (app+'CircuitReplay.cpp','    Record->SetNumberField(TEXT("veil_fraction"),VeilFraction);',
  '\n    Record->SetNumberField(TEXT("disk_ev"),DiskStops);'),
 (api,'    float VeilFraction=0.f;','\n    float DiskBoost=0.f;'),
 (impl,'        SHADER_PARAMETER(FVector4f, SunVector)','\n        SHADER_PARAMETER(float, DiskBoost)'),
 (impl,'                P->SunVector=V.SunVector;','\n                P->DiskBoost=V.DiskBoost;'),
 (shader,'float4 SunVector;','\nfloat DiskBoost;'),
 (shader,'        float movingDepth=MovingCube.SampleLevel(NearestSampler,ray,0).a/max(abs(ray.x),max(abs(ray.y),abs(ray.z)));\n#endif\n',response),
 (shader,'if(Precip.x+Precip.y>0 || CasterCount>0 ||',' DiskBoost>0. ||')]
def edit(top):
    pending={}
    for name,old,addition in edits:
        f=top/name
        txt=pending.get(f,f.read_text())
        if old+addition in txt:continue
        assert txt.count(old)==1,(name,old)
        pending[f]=txt.replace(old,old+addition)
    for f,txt in pending.items():f.write_text(txt)
def cloud_edit(f):
    value=f.read_text()
    for old,new in [
        ('CloudStudy<=5','CloudStudy<=7'),
        ('CloudStudy==2 || CloudStudy==5','CloudStudy==2 || CloudStudy>=5'),
        ('TEXT("Noise_Strength")),1.45f','TEXT("Noise_Strength")),CloudStudy==7 ? 1.26f : 1.45f'),
        ('CloudStudy==3?.64f:1.65f','(CloudStudy==3 || CloudStudy==6) ? .64f : (CloudStudy==7 ? .82f : 1.65f)')]:
        if new in value:continue
        assert value.count(old)==1,old
        value=value.replace(old,new)
    if value!=f.read_text():f.write_text(value)

def stage(test=False):
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)
        for file,_,_ in edits:
            (tmp/file).parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(root/file,tmp/file)
        edit(tmp)
        edit(tmp)
        shutil.copyfile(root/app/'CloudLayer.cpp',tmp/'CloudLayer.cpp')
        cloud_edit(tmp/'CloudLayer.cpp')
        cloud_edit(tmp/'CloudLayer.cpp')
    if not test:
        stage_fan.stage()
        edit(root)
        cloud_edit(root/app/'CloudLayer.cpp')
if __name__=='__main__':
    import sys
    if '--test' in sys.argv:stage(True)
    else:
        with claim():stage()
