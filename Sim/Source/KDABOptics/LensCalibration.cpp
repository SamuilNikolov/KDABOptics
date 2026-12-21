#include "OpticsFeed.h"
#include "Dom/JsonObject.h"

namespace {
// Bound the derivative across the entire optical gate, including narrow
// intervals between samples. The Bernstein convex hull is conservative.
bool PositiveSlope(const double* Coeff, int32 Left) {
    bool InRange=true;
    for(int32 I=0;I<5;++I) {
        if(!FMath::IsFinite(Coeff[I])) return false;
        if(Coeff[I]<.025 || Coeff[I]>16.) InRange=false;
    }
    if(InRange) return true;
    if(Left<=0 || Coeff[0]<.025 || Coeff[0]>16. || Coeff[4]<.025 || Coeff[4]>16.) return false;
    double L[5]={Coeff[0]}, R[5]={}, Temp[5];
    R[4]=Coeff[4];
    for(int32 I=0;I<5;++I) Temp[I]=Coeff[I];
    for(int32 K=1;K<=4;++K) {
        for(int32 I=0;I<5-K;++I) Temp[I]=(Temp[I]+Temp[I+1])*.5;
        L[K]=Temp[0]; R[4-K]=Temp[4-K];
    }
    return PositiveSlope(L,Left-1) && PositiveSlope(R,Left-1);
}

bool WithinGate(const FSensorModel& Sensor) {
    const double A=FMath::Square(FMath::DegreesToRadians(double(Sensor.Fov)*.5));
    const double U=3.*Sensor.K.X*A, V=5.*Sensor.K.Y*A*A;
    const double W=7.*Sensor.K.Z*A*A*A, X=9.*Sensor.K.W*A*A*A*A;
    const double Bounds[5]={1.,1.+U*.25,1.+U*.5+V/6.,1.+.75*U+.5*V+.25*W,1.+U+V+W+X};
    return PositiveSlope(Bounds,8);
}
}

bool AOpticsFeed::ApplyLens(int32 Index,const TSharedPtr<FJsonObject>& J,bool Intrinsics,FSensorModel* Staged) {
    // Stage a complete update before touching either the profile or its stamp.
    if(!J.IsValid() || Index<0 || Index>=6 || J->Values.Num()!=(Intrinsics?12:5)) return false;
    auto Next=Sensors[Index];
    auto Read=[&](const TCHAR* Key,double& V,double Lo,double Hi) {
        return J->HasTypedField<EJson::Number>(Key) && J->TryGetNumberField(Key,V)
            && FMath::IsFinite(V) && V>=Lo && V<=Hi;
    };
    double Stamp,Field,ExposureEV;
    if(!Read(TEXT("t"),Stamp,0.,1.e11) || Stamp<=Next.LastUpdate ||
       !Read(TEXT("fov"),Field,DirectCapture && !Staged && !Intrinsics ? 4. : 30.,240.) || !Read(TEXT("ev"),ExposureEV,0.,24.)) return false;
    Next.LastUpdate=Stamp;
    Next.Fov=float(Field);
    Next.EV=float(ExposureEV);
    Next.RelativeFocal=0;
    if(Intrinsics || Staged) {Next.Projection=0;Next.Fit=1;Next.Aspect=1.f;}
    if(Next.Projection==1 && Field>155.) return false;
    if(Intrinsics) {
        double X,Y,F;
        if(!Read(TEXT("cx_norm"),X,0,1)||!Read(TEXT("cy_norm"),Y,0,1)||
           !Read(TEXT("focal_norm"),F,0,8)||(F>0&&F<.05)) return false;
        Next.Cx=float(X);Next.Cy=float(Y);Next.RelativeFocal=float(F);
        for(int32 I=0;I<4;++I) {
            double V;
            if(!Read(*FString::Printf(TEXT("k%d"),I+1),V,-2,2)) return false;
            Next.K[I]=float(V);
        }
    }
    if(!WithinGate(Next)) return false;
    if(Staged) {
        *Staged=Next;
        return true;
    }
    Sensors[Index]=Next;
    UE_LOG(LogTemp,Display,TEXT("Optics lens cam%d fov=%.2f EV=%.2f intrinsic=%d"),Index,Field,ExposureEV,int32(Intrinsics));
    return true;
}
