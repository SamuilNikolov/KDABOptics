"""Report projected 737 body envelope at actual film timestamps for each native camera.
No estimate of scene occlusion. Uses authored hull vertices and the recorded lens.
"""
from native_pairs import stamps,read,ROOT,export,np
from passage_fit import directions,Fleet,envelope,lens_from_record

def measure(fleet,verts,folder,seconds):
    d=read(folder/'trial.json')
    camera=lens_from_record(dict(edge=d['edge'],cameras=d['lenses']),0,True)
    raw=directions(fleet,'B739',seconds,camera,verts)
    uv,ok=camera.project(raw+camera.eye)
    complete=ok.all(axis=1)
    some=ok.any(axis=1)
    width=np.ptp(uv[:,:,0],axis=1)
    height=np.ptp(uv[:,:,1],axis=1)
    # Duration is video slots, including true repeat frames. Content only
    # at the center of a crop does not count as a fully framed airframe.
    row=dict(run=folder.parent.name,frames=len(seconds),fully_inside=int(complete.sum()),
        partial=int((some&~complete).sum()),outside=int((~some).sum()),
        full_seconds=round(complete.sum()/30,3),start_scene_s=round(seconds[0],3),
        end_scene_s=round(seconds[-1],3))
    for tag,dimension in [('width',width),('height',height)]:
        for name,q in [('min',0),('median',50),('max',100)]:
            row[tag+'_'+name+'_px']=round(float(np.percentile(dimension[complete],q)),2) if complete.any() else ''
    return row

def run():
    rows=[]
    fleet,verts=Fleet(),envelope('B739')
    for p in sorted(ROOT.glob('N3_eye*')):
        if read(p/'state.json',{}).get('stage')!='complete':continue
        folder=p/'00_B739_ring'
        row=measure(fleet,verts,folder,stamps(folder))
        rows.append(row)
        print(*row.values())
    if rows:export('native_bounds.csv',rows)
if __name__=='__main__':run()
