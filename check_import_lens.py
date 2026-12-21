"""Check independent camera projection and inverse directions through a resize."""
import cv2
from import_lens import convert,footprint
from optical_calibration import preset,coefficients
from optics import np,axes,lens_from_record
from sitegeo import ROOT,save_json

def run():
    n=2048
    K=np.array([[687.,0,1006.25],[0,687.,1027.625],[0,0,1.]])
    D=np.array([-.03,.005,-.001,1.e-4])
    spec=convert(n,K,D,164)
    report=footprint(spec)
    assert not report['clips_by_circle'] and not report['clips_by_edge']
    # OpenCV coordinates are right, down and forward.
    rng=np.random.default_rng(6457)
    alpha=rng.uniform(-np.pi,np.pi,12000)
    omega=rng.uniform(0,np.deg2rad(81.9),12000)
    xyz=np.stack((np.sin(omega)*np.cos(alpha),np.sin(omega)*np.sin(alpha),np.cos(omega)),axis=1)
    truth=cv2.fisheye.projectPoints(xyz[:,None],np.zeros(3),np.zeros(3),K,D)[0][:,0,:]
    rotation=axes(83,21,12)
    local=xyz[:,[2,0,1]]*[1,1,-1]@rotation
    table={}
    for edge in [640,1024,1536,2048]:
        data=dict(cx=np.float32(spec['cx_norm'])*edge-.5,cy=np.float32(spec['cy_norm'])*edge-.5,
            fov=spec['fov'],k=coefficients(spec),focal_override_px=np.float32(spec['focal_norm'])*edge,
            enu=[0,0,0],forward=rotation[0],right=rotation[1],up=rotation[2])
        lens=lens_from_record(dict(edge=edge,cameras=dict(cam0=data)),0)
        xy,good=lens.project(local)
        expected=(truth+.5)*edge/n-.5
        recovered,valid=lens.rays(expected)
        error=float(np.linalg.norm(xy-expected,axis=1).max())
        chord=float(np.linalg.norm(local-recovered,axis=1).max())
        assert good.all() and valid.all() and error<.001 and chord<2.e-6
        table[edge]=dict(pixel_error=error,max_chord=chord)
    for mat in [K+np.diag([0,1,0]),K+np.eye(3,k=1),K*np.nan,np.eye(3)]:
        try:convert(n,mat,D,164)
        except ValueError:pass
        else:raise AssertionError(mat)
    clipped=footprint(preset('equidistant',160,cx=.41,focal=.5))
    assert clipped['clips_by_circle'] and clipped['clips_by_edge']
    assert abs(clipped['field_all_azimuths']-np.degrees(1.64))<2.e-5
    folder=ROOT/'Results/Intrinsics'
    folder.mkdir(exist_ok=True,parents=True)
    save_json(folder/'example.json',dict(size=n,K=K.tolist(),D=D.tolist(),field=164,timestamp=1))
    save_json(folder/'resize.json',dict(samples=len(local),checks=table,footprint=report,clipped=clipped))
    print('Camera projection and normalization',table)
if __name__=='__main__':run()
