"""Remove FlightGear simulation-only billboards, invisible click volumes and the fast-spin disc."""
from pathlib import Path
from collections import Counter
import numpy as np,shutil
root=Path(__file__).resolve().parent
scratch=root.parent/'KDAB_ADSB_DigitalTwin/SourceAssets/Prepared/Scratch/C172P/part_000.obj'
source=root/'SourceAssets/Fleet/C172P'
out=root/'SourceAssets/Cessna'
out.mkdir(exist_ok=True)
for asset in source.iterdir():
    if asset.suffix!='.obj':shutil.copy2(asset,out/asset.name)
materials=[]
for line in scratch.read_text().splitlines():
    if line.startswith('usemtl '):mat=line[7:]
    if line.startswith('f '):materials.append(mat)
vertices=[];lines=[];faces=[];indices=set();rejected=Counter()
for line in (source/'C172P.obj').read_text().splitlines():
    if line.startswith('v '):vertices.append(list(map(float,line.split()[1:])))
    elif line.startswith('f '):
        mat=materials[len(faces)]
        keep=mat not in ('FastProp','transparent','DefaultWhite.004','blockers_mat','Hotspot','Hotspot.001')
        faces.append(keep)
        if not keep:
            rejected[mat]+=1
            continue
        indices.update(int(s.split('/')[0])-1 for s in line.split()[1:])
        lines.append(line)
    elif line.startswith('vt '):
        _,u,v=line.split()
        lines.append(f'vt {u} {1-float(v):.7f}')
    elif not line.startswith('o '):lines.append(line)
assert len(faces)==len(materials)
pts=np.array(vertices)
used=pts[sorted(indices)]
a,b=used.min(0),used.max(0)
center=(a+b)/2;center[2]=a[2]
pts=(pts-center)*np.array([820.42,1097.28,267.97])/(b-a)
print('excluded faces',rejected,'original visible envelope cm',b-a)
with (out/'C172Airframe.obj').open('w') as f:
    f.write('# Adapted from FlightGear c172p GPL-2.0, see LICENSE\nmtllib C172P.mtl\no C172Airframe\n')
    for x,y,z in pts:f.write(f'v {x:.5f} {y:.5f} {z:.5f}\n')
    for line in lines:
        if not line.startswith(('mtllib','#')):f.write(line+'\n')
