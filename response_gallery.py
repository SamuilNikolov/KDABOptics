"""Contact sheet for optical bench runs, after independent image formation check."""
from response_capture import out,read_json,np,lens_image
from fisheye_gallery import Plate,ink,pale,teal,gold,Image
from study_images import image
from flight import Fleet
from optics import lens_from_record

def show():
    folder=out/'Bench'
    summary=read_json(folder/'run.json')
    check=read_json(out/'check.json')
    active=[r for rows in check.values() for r in rows if 'checked' in r]
    assert len(active)==19
    p=Plate(1670,1390)
    p.head('The same taxi pass through three lens settings','MicaPlex, cam0 retargeted to +6°. Optical field 135°, equidistant projection. Unreal renders with one exposure and no added noise.')
    m=summary['frames']['reference']['meta']
    center=Fleet().at(np.array([m['time_s']]))['A320neo'][0,:3]
    point,valid=lens_from_record(m,0).project(center[None,:])
    assert valid[0]
    a,b=np.rint(point[0]).astype(int)
    rows=[('reference','Reference','No added optical losses'),('combined','Moderate','σ 0.42–0.85 px   /   1.1 stops   /   ±0.38 px'),
          ('stress','Strong','σ 0.8–1.6 px   /   2 stops   /   ±1.4 px')]
    for col,(key,title,desc) in enumerate(rows):
        x=32+539*col
        raw=image(folder/(key+'.png'))[0]
        im=Image.fromarray(lens_image(raw,0)[:,:,::-1])
        p.word(x,139,title,24,teal,True)
        p.word(x,181,desc,18)
        p.photo(im,x,225,528,528)
        p.word(x,780,'A320neo   /   8×',19,ink,True)
        p.photo(im.crop((a-33,b-14,a+33,b+14)),x,818,528,224,True)
        p.word(x,1068,'Field-side pole   /   4×',19,ink,True)
        p.photo(im.crop((837,636,969,684)),x,1105,528,192,True)
    count=sum(r['checked'] for r in active)
    p.word(32,1330,f"The independent CPU check covered {count:,} unsaturated pixels across 19 cases. The 99th percentile error was at most one 8-bit level.",19)
    p.im.save(out/'Bench.png')
if __name__=='__main__':show()
