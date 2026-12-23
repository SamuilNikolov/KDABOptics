"""Matched synthetic tests of horizontal depth before and after a report change."""
import numpy as np

from .depth_change import COUNT, Monitor, contrast
from .reserve_protocol import identifier
from .span_component_trial import camera, endpoint, feed_for

# Early depth, late depth, late clock delay, late transverse and late up.
CASES = dict(noisy=(0,0,0,0,0), delay=(0,0,1,0,0),
             side25=(0,0,0,25,0), up10=(0,0,0,0,10),
             step50=(0,50,0,0,0), ground150=(0,150,0,0,0), ground500=(0,500,0,0,0),
             delay150=(0,150,1,0,0), side150=(0,150,0,25,0), up_ground150=(0,150,0,0,10),
             constant150=(150,150,0,0,0), anchored150=(150,300,0,0,0))
CONTROLS = dict(step50='noisy',ground150='noisy',ground500='noisy',delay150='delay',
                side150='side25',up_ground150='up10',anchored150='constant150')
SHARED = ('noisy','delay','up10','ground150','ground500','up_ground150')


def feed(state,case,sign):
    if case in SHARED:
        return feed_for(state,case,sign)
    before,after,delay,side,up = CASES[case]
    active = state[0]>=camera.ONSET
    delta = np.zeros_like(state[4])
    delta[:,:2] = state[4][:,:2]/np.linalg.norm(state[4][:,:2],axis=1)[:,None]
    delta *= np.where(active,after,before)[:,None]
    delta[active] += side*state[5][active]
    delta[active,2] = up
    changed = list(state)
    changed[6] = state[6]+sign*delta
    return camera.reports(changed,'delay' if delay else 'noisy',sign)


def audit(clip,fleet,row,used):
    """Only called after all estimates are final. No label enters the monitor."""
    keys = list(used)[-COUNT:]
    if not len(keys)==COUNT or row['from_s']!=keys[0]:
        raise ValueError('wrong audit history')
    first = min(used[t]['first_s'] for t in keys)
    first = min(first,min(used[t]['exposure_s'] for t in row['stamps_s'])-2.5)
    last = max(used[t]['last_s'] for t in keys)
    refs = [v for f,labels in zip(clip['optical'],clip['targets'],strict=True)
            if first<=f['t']<=last for o,v in zip(f['observations'],labels,strict=True)
            if o['track']==row['track']]
    if not refs or any(used[t]['track']!=row['track'] for t in keys):
        raise ValueError('broken measurement provenance')
    if any(v and v!=clip['actor'] for v in refs):
        return 'wrong',None
    if not all(refs):
        return 'unknown',None
    stamps = row['stamps_s']
    fits = [used[t] for t in stamps]
    horiz = np.array([f['ray_enu'][:2] for f in fits])
    lengths = np.linalg.norm(horiz,axis=1)
    axes = horiz/lengths[:,None]
    x = lengths*np.array([f['span_m'] for f in fits])
    truth = fleet.at(np.array(stamps))[clip['actor']][:,:3]-clip['eye']
    y = np.sum(axes*truth[:,:2],axis=1)
    baseline = contrast(stamps,axes,x,y,row['split'])
    return 'verified',{k:a['estimate_m'] for k,a in baseline.items()}


def block(fleet,clip,spec,source):
    seed = spec['seed']
    tag = ([spec['clip'],seed,5,'cadence836'] if source=='cadence'
           else ['pose843',clip['actor'],clip['phase'],seed])
    state = camera.signals(fleet,clip,5,int(identifier(tag)[:12],16))
    start = clip['optical'][0]['t']
    for case in CASES:
        reports = feed(state,case,(-1)**seed)
        end,used = endpoint(clip['optical'],reports)
        monitor = Monitor()
        if len(used)!=camera.INDEX+1:
            raise ValueError('incomplete endpoint support')
        for i,(t,fit) in enumerate(used.items()):
            if t!=reports.stamps['A'][i]:
                raise ValueError('different report clock')
            row = monitor.push(t,reports.points['A'][i],fit)
        link,reference,when = 'unavailable',None,None
        if row['status']=='estimated':
            stamps = row['stamps_s']
            split = row['split']
            if (used[stamps[split-1]]['last_s']>=start+camera.ONSET or
                    used[stamps[split]]['first_s']<=start+camera.ONSET or
                    used[stamps[split]]['exposure_s']-2.5<=start+camera.ONSET):
                raise ValueError('optical windows overlap onset')
            link,reference = audit(clip,fleet,row,used)
            when = fit['available_s']-start
        yield dict(case=case,link=link,decision_s=when,reference=reference,
                   prior=identifier([end['status'],end.get('span',dict(status='unavailable'))]),
                   result=row)
