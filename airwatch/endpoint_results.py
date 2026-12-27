"""Compare point estimates on exactly the same released optical decisions."""
import argparse
import json
from pathlib import Path

import numpy as np

from . import aid_distance as m
from . import aid_range_trials as earlier
from . import endpoint_trials as fresh
from .aid_range_results import bias
from .endpoint_fit import estimates,constrain
from .receiver_results import save


def panel(folder,source):
    spec = m.aid.validate(json.loads(m.aid.MODEL.read_text()))
    test = source.data(folder,'test')
    for j,(case,band) in enumerate(source.CASES):
        mode = m.aid.equipment(case)
        keep = np.arange(len(test[-1])//3)%len(source.CASES)==j
        meta,rows,x,ns = m.aid.take(test,keep)
        q = m.aid.extract(rows,x,ns,mode in ('clock','both'))
        labels = m.aid.targets(meta)
        original = q['verified'][0]
        for stress in ([False,True] if mode=='both' else [False]):
            limits = m.aid.limits(q,spec,mode,0,stress)
            cal = 'stress' if stress else 'nominal'
            for screen in ('verified','learn_step'):
                d = limits[screen]
                first = m.first_pass(abs(d),ns,10.)
                selected = np.zeros(len(d),bool)
                selected[first[first<len(d)]] = True
                proposed = estimates(rows,ns,selected)
                if not np.allclose(original[selected],proposed['interior'][selected],
                                   rtol=1.e-6,atol=1.e-5):
                    raise ValueError('different original step fit')
                points = dict(original=original,**constrain(proposed,d))
                ok,scores = m.errors(d,ns,labels,points)
                for row in m.report(scores,ok,band,case,screen,cal):
                    key = row['estimate']
                    row['bias_m'],row['bias_se'] = bias(points[key],first,labels['current'],ok)
                    row['issued'] = int(selected.sum())
                    selected_error = np.abs(original[selected]-proposed['interior'][selected])
                    row['replay_delta_m'] = float(selected_error.max(initial=0.))
                    yield row


def results(root):
    for name,panel_name,source in (('held','Endpoints',fresh),('earlier','AidRange',earlier)):
        for row in panel(root/panel_name,source):
            yield dict(panel=name,**row)


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path)
    p.add_argument('out',type=Path)
    a = p.parse_args()
    save(a.out,results(a.root))
