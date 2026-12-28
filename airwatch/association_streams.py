"""Read simultaneous camera fits and build separate two-fast-target projection tests."""
import json

import numpy as np

from optics import Lens,axes
from .live_delivery import dispatch
from .live_group import GroupTracker
from .live_group_audit import replay
from .live_pair import HZ,px


def streams(group,traces,support,timing=None):
    """Return query by track by (position, velocity) by ENU, plus audit flags."""
    q=px.pair.replay.QUERIES
    slots=np.rint(q*HZ).astype(int)
    tracks=[]
    flags=[]
    for key,obj in group.tracks.items():
        raw=np.full((len(q),2,3),np.nan)
        seen=np.array([s for s,_,_ in obj.matches])
        ok=support(key,obj)
        if len(ok)!=len(seen):
            raise ValueError('mismatched optical audit')
        bad=np.zeros(len(q),bool)
        for j,s in enumerate(slots):
            pred=traces[key].get(s,{}).get('prediction')
            if pred is None:
                continue
            raw[j]=pred
            used=(seen>=s-60)&(seen<=s)
            bad[j]=not used.any() or not ok[used].all()
        if timing is not None:
            (x,v,_,bad),_=dispatch(timing,(raw[:,0],raw[:,1],np.isfinite(raw[:,0,0]),bad),
                                   'hold100')
            raw=np.stack((x,v),axis=1)
        tracks.append(raw)
        flags.append(bad)
    if not tracks:
        return np.full((len(q),1,2,3),np.nan),np.zeros((len(q),1),bool)
    return np.stack(tracks,axis=1),np.stack(flags,axis=1)


def captured(base):
    if not (base/'complete').is_file():
        raise ValueError('incomplete simultaneous replay')
    data=json.loads((base/'live.json').read_text())
    shot,sky,take=base.name.split('_')
    if (data['summary']['shot'],data['summary']['sky'])!=(shot,sky):
        raise ValueError('scene does not match file')
    group,traces=replay(data)
    fleet,start,actor,pos,_=px.reference(shot)
    def support(key,obj):
        def eye(index):
            rows=[(r[0]/HZ,r[1+index]) for r in obj.matches]
            return px.proximity((group.lenses[index],rows,{}),fleet,start,actor)
        return eye(0)&eye(1)
    x,bad=streams(group,traces,support,data['timing'])
    info=dict(scene=shot,condition=sky,take=take)
    return info,x,bad,lambda t:pos(t+start),px.pair.basis()[0],actor


CASES=('parallel','separated','crossing','swap','restart','drop','lowcross')


def projected(case,seed):
    """Independent pinholes, with tracking IDs and noisy centers supplied directly."""
    if case not in CASES:
        raise ValueError('unknown projected scene')
    rng=np.random.default_rng(seed)
    def camera(sign):
        lens=Lens(None,dict(size=[1280,720],principal_px=[639.5,359.5],projection=1,
                            k=[0.]*4,fov=14.,fit=1))
        lens.R=axes(0.)
        lens.eye=np.array([sign*10.*np.sqrt(2.),0.,0.])
        return lens
    group=GroupTracker(camera(-1),camera(1))
    def pos(t):
        return np.column_stack((np.zeros_like(t),1450.-30.*t,np.full_like(t,5.)))
    t=np.arange(480)/HZ
    main=pos(t)
    other=main+[12.,-120.,7. if case=='lowcross' else 14.]
    if case=='separated':
        other[:,0]=65.
    if case in ('crossing','lowcross'):
        other[:,0]=(t-12.)*7.
    images=[]
    for lens in group.lenses:
        tracks=[]
        for p in (main,other):
            uv,inside=lens.project(p)
            if not inside.all():
                raise ValueError('target center outside field')
            tracks.append((uv+rng.normal(0.,.15,uv.shape),lens.f*10./p[:,1]))
        images.append(tracks)
    traces={}
    source={}
    for s in range(480):
        views=[]
        for i,eye in enumerate(images):
            rows=[]
            for j,(uv,w) in enumerate(eye):
                if case=='drop' and j==0 and 240<=s<360:
                    continue
                ident=1+j
                if s>=240 and case=='restart' and j==0:
                    ident=3
                if s>=240 and case=='swap':
                    ident=2-j
                rows.append(dict(track=ident,anchor_px=uv[s],width_px=w[s],model=None))
                source[i,s,ident]=j
            views.append(rows)
        for record in group.step(s,*views):
            traces.setdefault(record['key'],{})[s]=record
    def support(key,obj):
        return np.array([all(source[i,s,k]==0 for i,k in enumerate(key))
                         for s,_,_ in obj.matches])
    x,bad=streams(group,traces,support)
    info=dict(scene='projection',condition=case,take=str(seed))
    return info,x,bad,pos,np.array([0.,-1.,0.]),'projected'
