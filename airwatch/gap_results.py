"""Check repaired versus unaltered camera indications on paired histories."""
import argparse
from pathlib import Path

import numpy as np

from . import gap_trials as study
from .receiver_results import save
from .station_repair_results import read,summary

EXTRA = ('confirm','minimum','confirm_firm')


def agreement(x,y,minimum=False):
    """First same-sign pair, with its later delivery charged in full.

    Both cameras must have been verified for scoring. The detector itself
    only needs two responses with matching signs from the same target API.
    """
    field = study.FIELDS.index
    a,b = x[...,field('first')],y[...,field('first')]
    accept = ((x[...,field('response')]>0.) & (y[...,field('response')]>0.) & (a*b>0.))
    use_raw = (abs(a)<abs(b)) & minimum
    out = np.where(use_raw[...,None],x,y).copy()
    # Combine evaluation fields after selection. The revision is held
    # from the selected branch's own update through +3.5 s.
    for key in ('delay','early','verified'):
        i = field(key)
        op = np.minimum if key=='verified' else np.maximum
        out[...,i] = op(x[...,i],y[...,i])
    return np.where(accept[...,None],out,0.)


def results(folder):
    x = read(folder,study)
    raw,mean,firm = (x[:,:,:,study.METHODS.index(k)] for k in ('raw','mean','firm'))
    variants = np.stack([agreement(raw,mean),agreement(raw,mean,True),agreement(raw,firm)],axis=3)
    batch = np.concatenate((x,variants),axis=3)
    yield from summary(batch,study,('raw','naive','veto','mean'),EXTRA)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,results(a.folder))
