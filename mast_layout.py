"""Fixed roof layouts. Rotate each sensor in place on a 12 cm radius mount."""
from sitegeo import np,read_json
from ring_control import recipe,request,next_stamp,require_number
from optics import axes,Lens
from runway_pair import approach,aims
import argparse,time

def layout(angle,height,t):
    rig=read_json('Data/rig.json')
    require_number(height,0.5,10)
    heading=rig['heading_deg']
    if angle==30:array=approach
    elif angle==46:array=aims
    else:
        require_number(angle,90,220)
        array=[(heading+60*i,25,angle) for i in range(6)]
    packet=recipe(dict(fields=[q[2] for q in array],radius_m=.12,t=t,phase=0,pitch=25,ev=14,projection='equidistant'))
    for row,(az,el,field) in zip(packet['cameras'],array,strict=True):
        row.update(heading=(az-heading+180)%360-180,pitch=el,up=height-rig['mast_m'])
    return packet

def verify(cal,packet,check_position=True):
    rig=read_json('Data/rig.json')
    heading=rig['heading_deg']
    eye=Lens(rig,rig['cameras'][0]).eye
    for i,row in enumerate(packet['cameras']):
        c=cal['cameras'][f'cam{i}']
        assert c['fov']==row['fov'] and c['ev']==14 and c['k']==[0]*4
        assert c['cx']==c['cy']==(cal['edge']-1)/2 and not c['focal_override_px']
        if check_position:
            expected=eye+np.array([row['forward'],row['right'],row['up']])@axes(heading)
            np.testing.assert_allclose(c['enu'],expected,rtol=0,atol=.0002)
            basis=axes(heading+row['heading'],row['pitch'])
            np.testing.assert_allclose([c[n] for n in ('forward','right','up')],basis,rtol=0,atol=1e-6)

def apply(angle,height,seconds=10):
    state=request('state')
    if any(q['kind']=='rig' for q in state['last_received']):
        raise ValueError('This layout assumes the original MicaPlex pose. A rig move is already active.')
    if angle<90:
        # Direct capture is a launch option. Leave all sensors operable even on a cube-only lab.
        print('For narrow fields start the lab with --direct --cache-direct and --rooftop.')
    packet=layout(angle,height,next_stamp(state))
    request('layout/rig',packet)
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        reply=request('vision/calibration')
        cal=reply['calibration']
        stamp=cal.get('layout_stamp',-1)
        if stamp>packet['t']:raise ValueError('another client replaced this layout')
        if stamp==packet['t']:
            verify(cal,packet)
            return cal
        time.sleep(.05)
    raise TimeoutError('new calibration has not arrived')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--field',type=int,default=135,help='90–220 uniform, 30 or 46 for two approach views with four wide views')
    p.add_argument('--height',type=float,default=1.5,help='optical center metres above the estimated roof')
    args=p.parse_args()
    current=apply(args.field,args.height)
    print('Confirmed on frame layout',current['layout_stamp'])
    for name,c in current['cameras'].items():print(name,c['fov'],'direct' if c['direct'] else 'cube',np.round(c['enu'],3))
