"""Necessary visibility checks for a fixed-center background calibration attempt."""
from collections import Counter

import numpy as np

from . import reference_transfer as features
from .skyline_transfer import extract


def screen(gray,box):
    """Exclude candidate centers within a padded subject rectangle."""
    h,w=gray.shape
    if np.shape(box)!=(4,) or not np.isfinite(box).all():
        raise ValueError('expected a finite subject rectangle')
    l,t,r,b=box
    if not (0<=l<r<=w and 0<=t<b<=h):
        raise ValueError('expected an in-frame subject rectangle')
    dx=.12*(r-l)+8
    dy=.12*(b-t)+8
    def outside(x,y):
        return (x<l-dx)|(x>r+dx)|(y<t-dy)|(y>b+dy)
    contour=extract(gray)
    cols=np.arange(w)
    static=outside(cols,contour.y)&(contour.contrast>=8.)
    sf=features.extract(gray)
    keep=outside(*sf.xy.T)
    return int(static.sum()),features.Features(sf.size,sf.xy[keep],sf.descriptors[keep])


def audit(frames):
    """Consume ordered (grayscale frame, subject rectangle) pairs of fixed size.

    Only count possible inputs. Even a successful correspondence count does
    not prove a stationary landmark, calibrated pose or a valid time source.
    """
    counts=Counter(frames=0,contour_candidates=0,adjacent=0,feature_candidates=0,
                   max_columns=0,max_links=0)
    prior=None
    for image,box in frames:
        n,cur=screen(image,box)
        counts['frames']+=1
        counts['max_columns']=max(counts['max_columns'],n)
        counts['contour_candidates']+=int(n>=.44*cur.size[0])
        if prior is not None:
            if prior.size!=cur.size:
                raise ValueError('mixed resolutions')
            _,_,train=features.link(prior,cur)
            counts['adjacent']+=1
            counts['max_links']=max(counts['max_links'],len(train))
            counts['feature_candidates']+=int(train.sum()>=12 and (~train).sum()>=12)
        prior=cur
    if counts['frames']<2:
        raise ValueError('expected at least two frames')
    return dict(counts)
