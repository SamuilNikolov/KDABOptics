"""Count current, historical and obsolete statements across all 1 Hz releases."""
import argparse
import json
from pathlib import Path

import numpy as np

from .aid_cycle_floor import MODEL,LEVELS,extract,freeze,limits,parent,study,validate
from .aid_results import score
from .history_results import THRESHOLDS,summarize
from .receiver_results import save
from .split_scan_model import owners


def expired(d,ns,labels,threshold):
    prior = (labels['high']>0.)|(labels['low']<0.)
    ended = prior&(labels['current']==0.)
    reversed_sign = (labels['low']<0.)&(labels['high']>0.)
    sent = abs(d)>threshold
    idx = owners(ns)
    def shifted(mask):
        which = np.zeros(len(ns),bool)
        np.logical_or.at(which,idx,mask)
        return which.reshape(-1,3)[:,1:].sum(1)
    return dict(after_clear=shifted(sent&ended),
                wrong_reversal=shifted(sent&reversed_sign&(d*labels['current']<0.)))


def results(folder,spec):
    old = validate(spec)
    meta,rows,x,ns = study.data(folder,'test')
    q = extract(rows,x,ns)
    labels = parent.targets(meta)
    cases = study.CASES
    role,start,n = study.SETS['test']
    size = np.repeat([study.design('test',i,name)[0] for i in range(start,start+n)
                      for name in study.clips(role)],len(cases))
    for j,alpha in enumerate(LEVELS):
        bank = list(limits(q,old,spec,j))
        for threshold in THRESHOLDS:
            records,errors = {},{}
            for method,d,part in bank:
                r = score(d,part,ns,labels,size,threshold)
                errors[method] = r.pop('sum_error').reshape(-1,len(cases))
                r.update(expired(d,ns,labels,threshold))
                records['cycle',method] = r
            for row in summarize('aided',cases,n//12,records,alpha,threshold,
                                 baseline='verified',alternate='pair'):
                key,case = row['method'],row['case']
                if key.startswith('fixed_'):
                    row['calibration'] = 'both'
                elif key.startswith('stress_'):
                    row['calibration'] = 'stress'
                z = errors[key]
                num = z.sum() if case=='all' else z[:,cases.index(case)].sum()
                row['mae_m'] = round(float(num/row['supported']),4) if row['supported'] else ''
                yield row


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--freeze',type=Path)
    a = p.parse_args()
    spec = freeze(a.folder,a.freeze) if a.freeze else json.loads(MODEL.read_text())
    save(a.out,results(a.folder,spec))
