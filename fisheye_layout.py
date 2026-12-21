"""Six-sensor equidistant ring controls and continuous spherical coverage bounds."""
import argparse,math
from sitegeo import read_json

def angles(text):
    try:
        seq=tuple(float(q) for q in text.split(','))
    except ValueError:raise argparse.ArgumentTypeError('expected degrees or six comma-separated fields')
    if len(seq)==1:seq*=6
    if len(seq)!=6 or not all(30<=q<=240 for q in seq):
        raise argparse.ArgumentTypeError('use one or six full field angles between 30 and 240 degrees')
    return seq

def limits(pitch,lower=-4,rank=2):
    """Worst direction to the nearest, second or third nearest optical axis.

    The largest absolute azimuth gap to the kth closest axis is k times
    30 degrees. For k<=3 and a positive pitch the worst elevation over
    [lower,90] is either the bottom boundary or the zenith.
    """
    if rank not in (1,2,3) or not -45<=lower<=0 or not 0<=pitch<=90:raise ValueError('ring geometry')
    p,g,d=map(math.radians,(pitch,lower,30*rank))
    rim=math.degrees(math.acos(math.cos(p)*math.cos(g)*math.cos(d)+math.sin(p)*math.sin(g)))
    return rim,90-pitch

def optimal(lower=-4,rank=2):
    if rank not in (1,2,3) or not -45<=lower<=0:raise ValueError('invalid coverage constraint')
    # Equate the rim and zenith dot products to minimize the worst angle.
    g,d=map(math.radians,(lower,30*rank))
    p=math.degrees(math.atan2(math.cos(g)*math.cos(d),1-math.sin(g)))
    return p,2*max(limits(p,lower,rank))

def commands(fields=None,pitch=None,yaw=0,t=0,radius=0):
    if fields is not None and (len(fields)!=6 or not all(30<=a<=240 for a in fields)):raise ValueError('invalid FOV')
    if pitch is not None and not -90<=pitch<=90:raise ValueError('invalid pitch')
    if not -180<=yaw<=180:raise ValueError('invalid phase')
    if not 0<=radius<=.25:raise ValueError('invalid mount radius')
    rig=read_json('Data/rig.json')
    for i,cam in enumerate(rig['cameras']):
        if pitch is not None or yaw or radius:
            f,r,u=cam['offset_fru_m']
            if radius:
                a=math.radians(cam['yaw']+yaw)
                f,r=radius*math.cos(a),radius*math.sin(a)
            yield ('camera',cam['id'],dict(t=t,forward=f,right=r,up=u,heading=(cam['yaw']+yaw+180)%360-180,
                   pitch=cam['pitch'] if pitch is None else pitch,roll=cam['roll']))
        if fields is not None:
            yield ('lens',cam['id'],dict(t=t,ev=14.,fov=fields[i]))

def configure(hub,fields=None,pitch=None,yaw=0,t=0,radius=0):
    for args in commands(fields,pitch,yaw,t,radius):
        hub.push(*args)

def describe(fields,pitch=12,lower=-4):
    if len(set(fields))!=1 or pitch<0:return 'No uniform upper-sky guarantee for this layout.'
    rim,zenith=limits(pitch,lower)
    margin=fields[0]/2-max(rim,zenith)
    return f'Two-view geometric margin {margin:+.2f} deg for directions from {lower} deg elevation through zenith, before occlusion.'
