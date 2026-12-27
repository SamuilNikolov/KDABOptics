"""Compare displacement magnitudes across unobserved state ages."""
import argparse
import json
from pathlib import Path

import numpy as np

from .untimed_floor import MODEL,LEVELS,freeze,limits,study,summarize as inputs,targets,validate
from .aid_results import score
from .history_results import THRESHOLDS,summarize
from .receiver_results import save


def results(folder,spec):
    validate(spec)
    meta,rows,x,ns = study.data(folder,'test')
    q = inputs(rows,x,ns)
    labels = targets(meta)
    cases = study.CASES
    role,start,n = study.SETS['test']
    size = np.repeat([study.design('test',i,name)[0] for i in range(start,start+n)
                      for name in study.clips(role)],len(cases))
    for j,alpha in enumerate(LEVELS):
        bank = list(limits(q,spec,j))
        for threshold in THRESHOLDS:
            records,errors = {},{}
            for method,d,part in bank:
                r = score(d,part,ns,labels,size,threshold)
                errors[method] = r.pop('sum_error').reshape(-1,len(cases))
                records['age',method] = r
            for row in summarize('untimed',cases,n//12,records,alpha,threshold,
                                 baseline='step',alternate='pair'):
                key,case = row['method'],row['case']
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
