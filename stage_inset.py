"""Install local material hook only between serial experiment runs."""
from pathlib import Path
from session_guard import claim
root=Path(__file__).resolve().parent
folder=root/'Sim/Shaders'
def stage():
    source=folder/'Fisheye.usf'
    old=source.read_text()
    if 'InsetScatter(' in old:
        assert 'ReadoutFraction' in old
        assert 'PerspectiveWind(uv' in old
        assert 'SplitLayers(n,' in old
        for filename in ['InsetDetail.ush','PerspectiveWind.ush','MixedResolution.ush']:
            assert (folder/filename).read_bytes()==(root/filename).read_bytes()
        print('Inset shader already staged')
        return
    token='float3 WeatherRay('
    marker='        [branch] if(AirModel.x>0 && !(movingDepth>0 && movingDepth<depth))'
    branch='AirModel.x+AirModel.w+SupportDiameter>0.'
    relative=next(line for line in old.splitlines() if 'RunwayAir.ush' in line)
    assert all(old.count(x)==1 for x in (token,marker,branch))
    new=old.replace(token,relative.replace('RunwayAir.ush','InsetDetail.ush')+'\n'+token)
    new=new.replace(marker,marker.replace('AirModel.x','InsetDetail')+'\n            light=InsetScatter(light,ray,depth*.01);\n'+marker)
    new=new.replace(branch,'AirModel.x+AirModel.w+SupportDiameter+InsetDetail>0.')
    probe='        float2 sampleAt=uv*LayerWidth-0.5;'
    assert new.count(probe)==1
    new=new.replace(token,relative.replace('RunwayAir.ush','PerspectiveWind.ush')+'\n'+token)
    new=new.replace(probe,'''        [branch] if(CloudOffset.w>0.) {
            float3 shifted;
            if(PerspectiveWind(uv,shifted)) return shifted;
        }
'''+probe)
    wind=folder/'PerspectiveWind.ush'
    assert not wind.exists() or wind.read_bytes()==(root/wind.name).read_bytes()
    wind.write_bytes((root/wind.name).read_bytes())
    mixed=folder/'MixedResolution.ush'
    assert not mixed.exists() or mixed.read_bytes()==(root/mixed.name).read_bytes()
    mixed.write_bytes((root/mixed.name).read_bytes())
    common='    float3 p=n-f.x*dx-f.y*dy;'
    assert new.count(common)==1
    new=new.replace(token,relative.replace('RunwayAir.ush',mixed.name)+'\n'+token)
    new=new.replace(common,common+'\n    [branch] if(PlateScale==3u) return SplitLayers(n,dx,dy,f,p);')
    avg='    x=lerp(previous,x,rcp(float(SampleIndex+1)));'
    start='#if OPTICS_ACCUMULATE\n    float3 previous='
    assert new.count(avg)==new.count(start)==1
    new=new.replace('uint SampleCount;','uint SampleCount;\nfloat ReadoutFraction;')
    new=new.replace(start,'''    // Normalize the row exposure by bin overlap, not by ray count.
    // All samples are linear light. The center time bin is rendered last.
    [branch] if(ReadoutFraction!=0.) {
        uint middle=SampleCount/2u;
        uint chronological=SampleIndex+1u==SampleCount ? middle :
            (SampleIndex<middle ? SampleIndex : SampleIndex+1u);
        float row=clamp((float(tid.y)+.5-.5*float(Edge))/max(1.,2.*SensorGate.y-1.),-.5,.5);
        float duration=1.-abs(ReadoutFraction);
        float earliest=.5+row*ReadoutFraction-.5*duration;
        float a=float(chronological)/float(SampleCount);
        float b=float(chronological+1u)/float(SampleCount);
        float overlap=max(0.,min(earliest+duration,b)-max(earliest,a));
        x*=overlap/duration;
    }
'''+start)
    new=new.replace(avg,'    x=ReadoutFraction!=0. ? previous+x : lerp(previous,x,rcp(float(SampleIndex+1)));')
    new=new.replace('is a running average of linear light','accumulates linear light')
    dest=folder/'InsetDetail.ush'
    assert not dest.exists() or dest.read_bytes()==(root/'InsetDetail.ush').read_bytes()
    dest.write_bytes((root/'InsetDetail.ush').read_bytes())
    source.write_text(new,newline='\n')
    print('Staged local inset shader')
if __name__=='__main__':
    with claim():stage()
