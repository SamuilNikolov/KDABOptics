"""Stage the optional broad wing of the lens PSF only between UE sessions."""
from pathlib import Path
from session_guard import claim
folder=Path(__file__).resolve().parent/'Sim/Shaders'
helper="""
// Scatter a small amount of the captured linear signal. Horizontal
// luminance uses spare alpha during the first pass. The vertical pass
// completes the separable kernel before fringe, noise and the film curve.
// The radius scales with gate resolution, in fractions of sensor width.
float VeilFraction;
float VeilAxis(int2 p,int2 axis)
{
    float2 uv=(float2(p)+.5)/float(Edge);
    float2 stepUV=float2(axis)/float(Edge);
    float4 channel=FocusStage==0u ? float4(.2126,.7152,.0722,0.) : float4(0.,0.,0.,1.);
    float sum=dot(FocusInput.Load(int3(p,0)),channel);
    float sigma=clamp(float(Edge)/256.,1.5,5.);
    float exponent=-.72134752/(sigma*sigma);
    float weight=1.;
    // Each bilinear fetch combines two taps at their exact weight ratio.
    [unroll] for(int k=1;k<16;k+=2) {
        float a=exp2(float(k*k)*exponent);
        float b=exp2(float((k+1)*(k+1))*exponent);
        float2 offset=stepUV*(float(k)+b/(a+b));
        float4 lo=FocusInput.SampleLevel(FocusSampler,uv-offset,0);
        float4 hi=FocusInput.SampleLevel(FocusSampler,uv+offset,0);
        sum+=(a+b)*dot(lo+hi,channel);
        weight+=2.*(a+b);
    }
    return sum/weight;
}
"""
def stage():
    file=folder/'Fisheye.usf'
    original=file.read_text()
    key='uint FocusStage;'
    block='''        if(FocusStage==0 || Response.w!=0) {
            Result[tid.xy]=float4(x,1);
'''
    new='''        float wing=1.;
        [branch] if(VeilFraction>0.) {
            wing=VeilAxis(p,FocusStage==0 ? int2(1,0) : int2(0,1));
            if(FocusStage==1u) x=lerp(x,float3(wing,wing,wing),VeilFraction);
        }
        if(FocusStage==0 || Response.w!=0) {
            Result[tid.xy]=float4(x,wing);
'''
    if 'float VeilFraction;' in original:
        assert helper in original and new in original
        return
    assert original.count(key)==original.count(block)==1
    file.write_text(original.replace(key,key+helper).replace(block,new))
def both():
    import stage_solar
    stage_solar.stage()
    stage()

if __name__=='__main__':
    with claim():both()
