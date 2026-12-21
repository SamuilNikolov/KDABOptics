"""Develop raw Unreal radiance frames with one exposure for the entire capture."""
from pathlib import Path
import numpy as np,cv2,sys
cap=Path(__file__).resolve().parent/'Results/Capture'
exposure=float(sys.argv[1]) if len(sys.argv)>1 else 14.
names=['face'+str(i) for i in range(6)]+['C172P','DA42','DA62','B739','A320neo','WestRoof','Runway','Campus','Airfield','NorthLot','Entry','MastDown','Storage','Lab','Dock','Gable','Locker','Lobby','Crosswind','Taxiway','Wind','Board','Tower','Complex','Apron','Sightline']+[k+s for k in ('C172P','DA42','DA62') for s in ('Port','Starboard')]+[k+'Nose' for k in ('C172P','DA42','DA62','B739','A320neo')]
if len(sys.argv)>2:
    cap=cap.parent/{'site':'Scenery/Views','jet':'JetReview'}[sys.argv[2]]
    names=sorted(q.stem for q in cap.glob('*.hdr'))
    assert len(names)>=14
for name in names:
    path=cap/(name+'.hdr')
    rgb=cv2.imdecode(np.fromfile(path,np.uint8),cv2.IMREAD_UNCHANGED)[:,:,:3].astype(np.float32)
    print(name,np.round(np.percentile(rgb,[1,25,50,75,99]),3))
    if not np.isfinite(rgb).all(): raise ValueError('nonfinite radiance')
    x=np.maximum(0,rgb)*2**(-exposure)
    y=np.clip((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0,1)
    srgb=np.where(y<=.0031308,12.92*y,1.055*y**(1/2.4)-.055)
    cv2.imencode('.png',np.rint(srgb*255).astype('uint8'))[1].tofile(path.with_suffix('.png'))
