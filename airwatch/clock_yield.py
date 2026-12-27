"""Matched sensitivity at common decision deadlines on fresh timing draws."""
import argparse
import csv
from datetime import datetime
from pathlib import Path
import time

import numpy as np

from . import clock_wait as wait


FIRST = 7527000
CUTS = (3.,5.,8.,None)


def outcomes(row,limit):
    # A paired success always requires silence for the whole control episode.
    # Count early control alerts as false, even if they predate displacement.
    by = np.ones(3,dtype=bool) if limit is None else row[:,7]<=limit
    score = row[:,3].astype(bool)
    score[0] = bool(row[0,2])
    accurate = row[:,4].astype(bool)
    return np.column_stack((score&by,accurate&by,score&~by,row[:,0],row[:,5])).astype(bool)


def study(folder,count,until):
    if count<18 or count%9:
        raise ValueError('use complete timing blocks')
    def stop():
        return time.time()>=until or wait.run.stopped(folder) or (folder/'coherence'/'STOP').exists()
    groups = {}
    for i in range(count):
        for key,record in wait.trial(FIRST+i,stop):
            groups.setdefault(key,[]).append(np.stack([outcomes(record,c) for c in CUTS]))
        if (i+1)%45==0:
            print('Completed deadline draws',i+1,flush=True)
    for (case,offset,budget,method),records in groups.items():
        if len(records)!=count:
            raise ValueError('incomplete group')
        a = np.stack(records)
        b = np.stack(groups[case,offset,0.,'hold'])
        for j,limit in enumerate(CUTS):
            for k,arm in enumerate(('control','forward','backward')):
                present = a[:,j,k,0]
                baseline = b[:,j,k,0]
                delta = 100.*(present.astype(float)-baseline).reshape(-1,9).mean(axis=1)
                timely,within,late,absent,expired = a[:,j,k,:].sum(axis=0)
                yield dict(case=case,offset=offset,budget_s=budget,method=method,arm=arm,
                           cutoff_s=limit or 'episode',n=count,timely=int(timely),
                           within5=int(within) if k else '',after_cut=int(late),
                           no_candidate=int(absent),expired=int(expired),
                           added=int((present&~baseline).sum()),lost=int((~present&baseline).sum()),
                           delta_pp=round(delta.mean(),4),
                           paired_se_pp=round(delta.std(ddof=1)/np.sqrt(len(delta)),4))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--count',type=int,default=360)
    p.add_argument('--until',type=datetime.fromisoformat,required=True)
    a = p.parse_args()
    if a.until.tzinfo is None or not 0<a.until.timestamp()-time.time()<=10800 or a.output.exists():
        p.error('fresh output and timezone-aware deadline within three hours required')
    data = list(study(a.folder,a.count,a.until.timestamp()))
    with a.output.open('x',encoding='utf8',newline='') as f:
        writer = csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n')
        writer.writeheader()
        writer.writerows(data)
