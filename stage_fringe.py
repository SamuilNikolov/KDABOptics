"""Install the opt-in western rim tests between UE sessions. No changes to camera poses."""
from pathlib import Path
from session_guard import claim
src=Path(__file__).resolve().parent/'Sim/Source/KDABOptics/OpticsDisplay.cpp'
anchor='        if(FParse::Param(FCommandLine::Get(),TEXT("OpticsHorizon"))) {'
block="""        // Extend the western canopy streaming coverage along the 254 degree
        // sightline. Capped nadir patches avoid applying telephoto LOD citywide.
        if(Ridge>=10 && Ridge<=12) {
            const FVector Rim[]={{-2440,-607,178},{-2750,-680,182},{-3060,-756,190},
                {-3380,-850,198},{-2645,-480,153},{-2995,-561,168}};
            const int32 Count=Ridge==10?3:(Ridge==11?4:6);
            for(int32 N=0;N<Count;++N) {
                const FVector P=Rim[N];
                const FVector Point(P.X*100.,-P.Y*100.,P.Z*100.);
                ViewIds.Add(Manager->AddCamera(FCesiumCamera(FVector2D(1536,1536),Point,FRotator(-90,0,0),94)));
            }
        }
"""
def stage(test=False):
    old=src.read_text()
    flag='const int32 Width=Ridge>=2 ? 2560:1536;'
    bounded='const int32 Width=Ridge==2 ? 2560:1536;'
    if block in old:
        assert bounded in old
        return
    assert old.count(anchor)==old.count(flag)==1
    updated=old.replace(anchor,block+anchor).replace(flag,bounded)
    assert updated.replace(block,'').replace(bounded,flag)==old
    if not test:src.write_text(updated)
if __name__=='__main__':
    import sys
    if '--test' in sys.argv:stage(True)
    else:
        with claim():stage()
