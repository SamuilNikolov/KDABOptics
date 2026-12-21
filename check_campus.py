"""Validate rendered foreground, ground registration and material-facing geometry."""
from sitegeo import *
from audit_tiles import out,inspect
from campus import axes,cam,rows,local
from forecourt import Geometry
from ground import Ground
from PIL import Image,ImageDraw,ImageFont
from scipy.spatial.distance import pdist
import cv2
def checks():
    p,f,uv,texture,_=inspect(out/'surface_campus.glb')
    assert texture.shape==(4096,4096,3) and len(f)==2876
    scan=read_json('Results/scan.json')
    assert all((ROOT/'Data/Lidar'/name).exists() for name in scan['nodes'])
    g=Ground()
    stalls=list(rows())
    info=read_json('Results/forecourt.json')
    park=np.asarray([q['xyz'] for q in info['vehicles']])
    names=[q['stall'] for q in info['vehicles']]
    assert len(set(names))==len(names) and len(stalls)==info['spaces']
    # The vehicle reference rests on the average of four terrain samples.
    # A centre check alone fails where a rigid vehicle straddles DEM facets.
    centre_error=np.max(abs(g.z(park[:,:2])-park[:,2]))
    assert centre_error<=info['max_wheel_plane_residual_m']+.0001
    points,_,_,_,_=inspect(out/'forecourt.glb')
    errors=[]
    offset=0
    for i in range(len(stalls)):
        offset+=24  # concrete stop, six independent faces
        if i not in names:continue
        car=info['vehicles'][names.index(i)]
        reference=Geometry()
        reference.vehicle(car['body_colour'],car['suv'])
        vertices=points[offset:offset+len(reference.verts)]
        offset+=len(vertices)
        tire=np.abs(np.asarray(reference.verts)[:,2])<1.e-6
        bottom=np.unique(vertices[tire],axis=0)
        assert len(bottom)==8
        contact=np.stack([bottom[np.linalg.norm(bottom-q,axis=1)<.35].mean(0) for q in bottom])
        assert len(np.unique(contact,axis=0))==4
        errors.extend((contact[:,2]-g.z(contact[:,:2])).tolist())
    # The original fitted wheel centres are at +/-0.847 m. The tire mesh
    # spans 0.730 through 0.949 m, so its geometric centre is at 0.8395 m.
    wheel_error=float(np.max(np.abs(errors)))
    print('Largest serialized contact gap',wheel_error)
    assert wheel_error<.025 and abs(wheel_error-info['max_wheel_plane_residual_m'])<.001
    dist=pdist(park[:,:2]).min()
    assert dist>2.6
    # Vehicles use winding-sensitive surfaces even with double-sided glTF metadata.
    facing=[]
    for suv in [False,True]:
        geo=Geometry()
        geo.vehicle(1,suv)
        xyz=np.asarray(geo.verts)[np.asarray(geo.faces)]
        tri=xyz[:11*12*2]
        normals=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
        roofs=np.arange(10,len(tri),24)
        assert normals[roofs,2].min()>.01
        facing.extend(normals[roofs,2].tolist())
    tile=read_json('Results/tile_check.json')['totals']
    loaded='TILE_LOAD 100.0 '+str(tile['primitives'])+' ' in (ROOT/'Results/capture.log').read_text(errors='ignore')
    assert loaded
    result=dict(loaded=loaded,ground_returns=scan['ground_points'],source_nodes=len(scan['nodes']),
        site_triangles=len(f),parking=info['parked'],closest_car_centers_m=dist,
        wheel_plane_error_m=float(np.max(np.abs(errors))),centre_error_m=centre_error,outward_vehicle_roof_faces=len(facing),
        site_uv_error_m=next(x['max_uv_error_m'] for x in read_json('Results/surface_check.json')['surface_detail'] if 'campus' in x['name']))
    print(result)
    save_json('Results/park_qa.json',result)
    return result

def review():
    data=checks()
    board=Image.new('RGB',(1800,1176),'#0a1826')
    d=ImageDraw.Draw(board)
    def label(x,y,msg,size,bold=False,col='#d8e6ed'):
        d.text((x,y),msg,font=ImageFont.truetype('C:/Windows/Fonts/segoeui'+('b' if bold else '')+'.ttf',size),fill=col)
    def picture(filename,box,x,y,width,height):
        a=Image.open(ROOT/f'Results/Capture/{filename}.png').convert('RGB').crop(box)
        board.paste(a.resize((width,height),Image.Resampling.LANCZOS),(x,y))
    teal='#60dfc1'
    label(44,26,'KDAB    /    MICAPLEX     •     UNREAL ENGINE AND CESIUM 3D TILES',20,True,teal)
    label(42,66,'The rooftop station and its surroundings',42,True)
    label(44,133,'The two left views use the same camera pose and exposure. The right views show the reconstructed foreground.',22)
    for j,caption in enumerate(['Earlier terrain','Ground detail from lidar intensity']):
        y=189+j*442
        label(44,y,caption,22,True)
        picture('Campus'+('_prior' if not j else ''),(0,430,1536,1102),44,y+43,855,374)
    label(935,189,'MicaPlex entrance and parking area',22,True)
    picture('NorthLot',(0,246,1536,918),935,232,822,360)
    label(935,631,'Downward inspection from the virtual mast',22,True)
    picture('MastDown',(0,240,1536,940),935,674,822,374)
    label(44,1082,f"{data['source_nodes']} local lidar files    /    {data['ground_returns']:,} ground returns    /    12.5 cm texture spacing    /    {data['parking']} simulated cars",22,True,teal)
    label(44,1126,'The 2018 Volusia point cloud constrains the layout. Surface finishes, facade details, cars and landscaping are illustrative.',20)
    board.save(ROOT/'Results/CampusReview.png')
if __name__=='__main__':review()
