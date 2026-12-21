"""Alternative arrangements that retain the original six physical eye positions."""
from sitegeo import read_json,np,runways
from mast_layout import layout,verify
from optics import axes
from optical_calibration import preset
from ring_control import optical_keys

names=('ring','approach','sector','split','opposed')
def design(name,height=1.5,t=1):
    if name not in names:raise ValueError('unknown optical layout')
    packet=layout(135 if name=='ring' else 46 if name=='sector' else 30,height,t)
    if name in ('split','opposed'):
        # Two independently antipodal pairs. One pair is sufficient for the
        # full sphere since the half angles add to 190 degrees in each pair.
        # Aim along the inbound extensions of both 07 runways. No trajectory input.
        heading=read_json('Data/rig.json')['heading_deg']
        for idx,key in enumerate(('07L','07R')):
            unit=runways[key][1]
            az=(np.degrees(np.arctan2(-unit[0],-unit[1]))+360)%360
            az+=(-3,3)[idx]
            for eye,reverse in [(1 if idx==0 else 4,False),(2 if idx==0 else 3,True)]:
                row=packet['cameras'][eye]
                field=190 if name=='opposed' else (230 if reverse else 150)
                d=preset('equidistant',field,t)
                row.update({k:d[k] for k in optical_keys})
                row.update(heading=float((az+180*int(reverse)-heading+180)%360-180),pitch=-8 if reverse else 8)
        check_opposites(packet)
    return packet

def check_opposites(packet):
    def unit(row):return axes(row['heading'],row['pitch'])[0]
    q=packet['cameras']
    margins=[]
    for a,b in ((1,2),(4,3)):
        np.testing.assert_allclose(unit(q[a]),-unit(q[b]),rtol=0,atol=1e-10)
        margins.append(((q[a]['fov']+q[b]['fov'])/2-180)/2)
    assert min(margins)>0
    return min(margins)

def validate(cal,name,height):
    verify(cal,design(name,height))
    if name!='ring':
        # In a dedicated approach lab, keep separate source renders for the two narrow channels.
        for i,c in cal['cameras'].items():
            assert c['direct']==(i in ('cam0','cam5'))
            assert c['cached_detail']==c['direct']

def apply(name,height,seconds=8):
    return send(lambda stamp:design(name,height,stamp),seconds)

def apply_ring(field,pitch,height,radius,seconds=8):
    from ring_control import recipe
    def build(stamp):
        p=recipe(dict(t=stamp,fields=[field]*6,radius_m=radius,pitch=pitch,phase=0,ev=14,projection='equidistant'))
        for q in p['cameras']:q['up']=height-read_json('Data/rig.json')['mast_m']
        return p
    return send(build,seconds)

def send(build,seconds):
    import time
    from ring_control import request,next_stamp
    state=request('state')
    if any(q['kind']=='rig' for q in state['last_received']):
        raise ValueError('Layout assumes the original roof position. Rig poses are active.')
    packet=build(next_stamp(state))
    request('layout/rig',packet)
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        cal=request('vision/calibration')['calibration']
        stamp=cal.get('layout_stamp',-1)
        if stamp>packet['t']:raise ValueError('another client replaced this layout')
        if stamp==packet['t']:
            verify(cal,packet)
            return cal
        time.sleep(.04)
    raise TimeoutError('layout has not appeared in the stream')
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('name',choices=names)
    p.add_argument('--height',type=float,default=1.5)
    args=p.parse_args()
    cal=apply(args.name,args.height)
    for key,c in cal['cameras'].items():
        print(key,c['fov'],'direct' if c['direct'] else 'cube',np.round(c['enu'],3))
    print('Confirmed live layout',cal['layout_stamp'])
