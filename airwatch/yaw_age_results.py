"""Compare measurement allowances on coupled and earlier camera fault studies."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import anchor_trials as clean
from . import optical_fault_trials as stress
from . import yaw_age_trials as joined
from .anchor_floor import targets
from .history_floor import LEVELS
from .history_results import THRESHOLDS,outcomes,summarize
from .yaw_age_floor import MODEL,freeze,prepare,limits,validate
from .receiver_results import save


def results(root,spec):
    old = validate(spec)
    for label,study,folder in (('coupled',joined,'YawAge'),('fault',stress,'Fault'),
                               ('anchor',clean,'Anchor')):
        meta,rows,x,ns = study.data(root/folder,'test')
        labels = targets(meta)
        packed = prepare(rows,x,ns,old)
        role,start,n = study.SETS['test']
        size = np.repeat([study.design('test',i,name)[0] for i in range(start,start+n)
                          for name in study.clips(role)],len(study.CASES))
        for j,alpha in enumerate(LEVELS):
            bank = limits(packed,old,spec,j)
            for threshold in THRESHOLDS:
                records = {('coupled',key):outcomes(d,ns,labels,size,threshold)
                           for key,d in bank.items()}
                for row in summarize(label,study.CASES,n//12,records,alpha,threshold,
                                     baseline='recal',alternate='envelope'):
                    if row['method']=='prior':
                        row['calibration'] = 'fault'
                    yield row


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--freeze',type=Path)
    a = p.parse_args()
    spec = freeze(a.root/'YawAge',a.freeze) if a.freeze else json.loads(MODEL.read_text())
    save(a.out,results(a.root,spec))
