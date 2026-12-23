"""Replay a 25 m change and three separate supplemental simulator angles on a B739 landing."""
import numpy as np

from flight import Fleet
from sitegeo import llh
from . import attitude_weather as weather
from .offset_case import prepare
from .receiver import Receiver
from .reserve_protocol import digest,identifier
from .step_replay import verified_clip

CLIP = 'WX_ReserveLight_landing_B739'
SEED = 920
SHIFT = [10.,6.,5.]


def events(clip):
    """Set the fixture. Neither reference identity nor change time is sent to the receiver."""
    signals,values,_ = weather.state(Fleet(),clip,SEED)
    feed = weather.reports(signals,'side25',1)
    positions = llh(np.asarray(feed.points['A']))
    values += np.array(SHIFT)*(signals[0]>=7.)[:,None]
    items = [dict(kind='frame',arrival_s=f['t'],data=f) for f in clip['optical']]
    for t,(lon,lat,h),angles in zip(signals[1],positions,values,strict=True):
        report = dict(id='A',t=float(t),lon=float(lon),lat=float(lat),h=float(h),
                      **dict(zip(weather.ANGLES,map(float,angles))))
        items.append(dict(kind='report',arrival_s=float(t),data=report))
    for f in clip['optical']:
        items.append(dict(kind='tick',arrival_s=round(f['t']+.25,9)))
    return sorted(items,key=lambda e:(e['arrival_s'],e['kind']=='tick'))


def trace(clip):
    inputs = events(clip)
    output = list(Receiver('A',pose=True,motion_fit=True).run(inputs))
    frames = [x for x in output if x['kind']=='exposure']
    # Reference association is used only for a post hoc demonstration audit.
    start = clip['optical'][0]['t']
    packets = []
    for i,(r,obs,targets) in enumerate(zip(frames,clip['optical'],clip['targets'],strict=True)):
        if (r['simulated_flush'] or r['t']!=obs['t'] or abs(r['decision_s']-r['t']-.25)>1.e-7):
            raise ValueError('delivery did not match the configured hold')
        labels = {o['track']:k for o,k in zip(obs['observations'],targets,strict=True)}
        for item in r['reports']:
            valid = item['track'] is not None and labels[item['track']]==clip['actor']
            pose = item['pose'].get('estimates',{})
            angles = [pose.get(k,{}).get('level',{}).get('value') for k in weather.ANGLES]
            x = item.get('residual',{})
            packets.append(dict(index=i,stamp=item['t']-start,exposure=r['t']-start,
                                decision=r['decision_s']-start,track=item['track'],support=item['support'],
                                model=x.get('visual_model'),verified=valid,angles=angles,
                                right=x.get('report_right_m'),up=x.get('report_up_m'),
                                step=item.get('motion_fit',{}).get('right_up_m')))
    if len(packets)!=80 or output[-1]['pending']:
        raise ValueError('unaccounted reports')
    return packets,dict(input=identifier(inputs),output=identifier(output))


def checked(root):
    clip = verified_clip(root/'Cadence836',CLIP)
    packets,receipt = trace(clip)
    rec,frames,ref = prepare(root/'IntegrityInputs','Light','landing','B739')
    if (clip['source']!=ref['frames_sha256'] or rec.fps!=30 or len(frames)!=480
            or any(f['frame']!=i or abs(rec.scene[i]-f['t'])>1.e-6 or clip['optical'][i]['t']!=f['t']
                   for i,f in enumerate(frames))):
        raise ValueError('unexpected input times')
    receipt.update(capture=digest(rec.path/'Live.mp4'),optical=clip['source'],seed=SEED,
                   angles=SHIFT,side_m=25,hold_ms=250,clip=CLIP)
    return rec,frames,packets,receipt
