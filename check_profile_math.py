"""Characterize radial law approximations and verify finite inverse projection."""
from optical_calibration import preset,profiles,coefficients,safe_slope,validate_profile
from optics import radial,Lens,axes
from sitegeo import ROOT,np,save_json

def run():
    out=ROOT/'Results/Intrinsics'
    out.mkdir(exist_ok=True,parents=True)
    results={}
    for mode in profiles:
        worst=0.;inverse=0.;trial=None
        for field in (30,46,90,120,135,150,160,170,180,190,210,220,240):
            if mode=='orthographic' and field>170:continue
            a=preset(mode,field)
            k=coefficients(a)
            assert safe_slope(field,k)
            theta=np.linspace(0,np.radians(field/2),20000)
            ideal={'equidistant':theta,'equisolid':2*np.sin(theta/2),
                   'orthographic':np.sin(theta),'stereographic':2*np.tan(theta/2)}[mode]
            fit=radial(theta,k)
            err=float(np.max(abs(fit/fit[-1]-ideal/ideal[-1]))*512)
            if err>=worst:trial=field;worst=err
            cam=Lens(None,dict(k=k,size=[1024,1024],fov=field,principal_px=[511.5,511.5]))
            cam.eye=np.array([600.,242.,50.])
            cam.R=axes(54,17,-33)
            az=theta[:-1]*45
            points=cam.eye+100*np.stack([np.cos(theta[:-1]),np.sin(theta[:-1])*np.cos(az),np.sin(theta[:-1])*np.sin(az)],1)@cam.R
            xy,ok=cam.project(points)
            rays,valid=cam.rays(xy)
            assert np.all(ok&valid)
            inverse=max(inverse,float(np.linalg.norm(rays-(points-cam.eye)/100,axis=1).max()))
        results[mode]=dict(max_radial_px=worst,fov=trial,maximum_chord_error=inverse)
        print(mode,results[mode])
        assert worst<.4 and inverse<1.e-6
    # Independent quartic critical points for a seeded range of coefficients.
    rng=np.random.default_rng(8537)
    accepted=0
    for i in range(1500):
        fov=int(rng.integers(30,241))
        k=np.asarray(rng.uniform(-1,1,4)/[2,3,6,10],dtype=np.float32).astype(float)
        poly=np.r_[1,k*np.array([3,5,7,9])]
        stop=np.radians(fov/2)**2
        crit=np.polynomial.polynomial.polyroots(np.polynomial.polynomial.polyder(poly))
        knots=[0.,stop,*[q.real for q in crit if abs(q.imag)<1.e-9 and 0<q.real<stop]]
        check=np.polynomial.polynomial.polyval(knots,poly)
        passed=safe_slope(fov,k)
        if passed:
            assert min(check)>=.025-1.e-9 and max(check)<=16+1.e-9
            accepted+=1
    for obj in [dict(preset('equisolid',160),k1=-1.),dict(preset('equidistant',190),focal_norm=.00001)]:
        try:validate_profile(obj)
        except ValueError:pass
        else:raise AssertionError('invalid profile accepted')
    assert 70<accepted<1450
    save_json(out/'profiles.json',dict(samples=1500,accepted=accepted,profiles=results))
if __name__=='__main__':run()
